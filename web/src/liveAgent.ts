/**
 * Browser side of the real-time voice agent (/ws/agent).
 *
 * - Mic: getUserMedia with echo cancellation + noise suppression, downsampled to 16 kHz PCM16, sent every ~100 ms.
 * - Speaker: 24 kHz PCM chunks scheduled back-to-back on one AudioContext (no gaps between chunks).
 * - Barge-in: when the worker starts talking while Bolo is speaking, playback stops immediately on the phone
 *   (Gemini usually finishes generating before playback ends, so waiting for the server is too late).
 * - Latency: end of the worker's speech (local energy VAD) to the first reply audio chunk, measured in the browser.
 */

export type AgentEvent = { type: string; [k: string]: any };

export type LiveAgentOptions = {
  language: string;
  worker: string;
  tenantId: string;
  sessionId: string;
  endpoint?: "/ws/agent" | "/ws/onboarding";
  ui?: string;
  onEvent: (e: AgentEvent) => void;
  onState?: (s: { connected: boolean; listening: boolean; speaking: boolean; thinking: boolean }) => void;
};

const SPEECH_RMS = 0.02; // float32 RMS above which the mic frame counts as speech
const BARGE_IN_FRAMES = 2; // consecutive loud frames needed to interrupt playback

export class LiveAgent {
  private ws: WebSocket | null = null;
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private proc: ScriptProcessorNode | null = null;
  private playHead = 0;
  private sources: AudioBufferSourceNode[] = [];
  private loudFrames = 0;
  private lastSpeechAt: number | null = null;
  private awaitingReply = false;
  private thinking=false;
  private replyTimer:ReturnType<typeof setTimeout>|null=null;
  private latencies: number[] = [];
  private lastInputKind: 'audio'|'text'|'context' = 'context';
  private speechTurnId = '';
  private speaking = false;
  private connected = false;
  // Off screen on the demo console: no listening and no voice, so two phones never answer the same speech.
  private background = false;
  private micWanted = false;
  // Bolo spoke while this phone was off screen, so nobody heard it (for example the POD announcement).
  private missedReply = false;
  constructor(private opts: LiveAgentOptions) {}

  get isConnected() {
    return this.connected;
  }

  /** Open the Gemini Live session (no mic yet) so it is ready before the worker speaks. */
  async connect() {
    if (this.ws) return;
    const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
    if (!this.ctx || this.ctx.state === "closed") this.ctx = new AudioCtx();
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const q = new URLSearchParams({
      language: this.opts.language,
      worker: this.opts.worker,
      tenant_id: this.opts.tenantId,
      session_id: this.opts.sessionId,
      ...(this.opts.ui ? { ui: this.opts.ui } : {}),
    });
    const socket = new WebSocket(`${proto}://${window.location.host}${this.opts.endpoint || "/ws/agent"}?${q}`);
    this.ws = socket;
    socket.onmessage = (ev) => { if (this.ws === socket) this.onMessage(ev); };
    socket.onerror = () => {
      if (this.ws !== socket) return;
      this.connected = false;
      this.emitState();
    };
    socket.onclose = () => {
      if (this.ws !== socket) return;
      this.connected = false;
      this.clearReply();
      this.ws = null;
      this.emitState();
      this.opts.onEvent({ type: "closed" });
    };
  }

  /** Start listening (needs a user gesture for audio playback and mic permission). */
  private audioBlocked = false;
  /** Must be called directly from a tap, before waiting for permission or the socket. */
  async enableAudio() {
    if (!this.ctx || this.ctx.state === "closed") {
      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      this.ctx = new AudioCtx();
    }
    const ctx=this.ctx;
    try {
      // Call resume in the gesture's stack, including Safari's interrupted state.
      const resuming=ctx.state !== "running" ? ctx.resume() : Promise.resolve();
      const silent=ctx.createBufferSource();
      silent.buffer=ctx.createBuffer(1,1,ctx.sampleRate);
      silent.connect(ctx.destination);silent.start();
      await resuming;
      if(this.ctx!==ctx || ctx.state!=="running")throw Error("Audio is blocked");
      const repeat=this.audioBlocked;
      this.audioBlocked=false;
      this.opts.onEvent({type:"audio_unlocked"});
      if(repeat && this.connected)this.sendContext("The browser previously blocked your audio. Briefly repeat only your latest assistant question in the selected language. Do not repeat or execute any tool action, confirmation, or transaction.");
      return true;
    } catch {
      this.audioBlocked=true;
      this.opts.onEvent({type:"audio_blocked"});
      return false;
    }
  }
  private micStarting = false;
  async enableMic() {
    if (this.background) { this.micWanted = true; return; }
    if (this.micStarting || this.proc) return;
    this.micStarting = true;
    try {
      const audioReady=this.enableAudio();
      if (!this.ws) void this.connect();
      await audioReady;
      const stream = await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true,channelCount:1}});
      if (this.background || !this.ws || !this.ctx) { stream.getTracks().forEach(track=>track.stop()); return; }
      this.stream = stream;
      this.startMic();
    } catch {
      this.stream = null;
      this.opts.onEvent({type:"mic_unavailable"});
    } finally { this.micStarting = false; }
  }

  disableMic() {
    this.proc?.disconnect();
    this.proc = null;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    this.emitState();
  }

  get micOn() {
    return !!this.proc;
  }

  /** Mute this phone while it is off screen; restore the mic it had when it comes back. */
  setBackground(on: boolean) {
    if (on === this.background) return;
    if (on) {
      this.micWanted = this.micOn;
      this.disableMic();
      this.stopPlayback();
      this.background = true;
    } else {
      this.background = false;
      if (this.micWanted) void this.enableMic();
      if (this.missedReply && this.connected) { this.missedReply = false; this.opts.onEvent({ type: "missed_reply" }); }
    }
  }

  /** Reopen the Gemini session in another language, keeping the mic and speaker running so the new greeting plays at once. */
  async switchLanguage(language: string) {
    if (this.opts.language === language && this.ws) return;
    this.clearReply();this.awaitingReply=false;
    const previous=this.ws;
    this.ws=null;
    previous?.close();
    this.stopPlayback();
    this.connected=false;
    this.emitState();
    this.opts={...this.opts,language};
    if (this.ctx?.state === "suspended") this.ctx.resume().catch(() => undefined);
    await this.connect();
  }

  async restartEntry(sessionId: string) {
    this.clearReply();this.awaitingReply=false;
    const previous=this.ws;
    this.ws=null;
    previous?.close();
    this.stopPlayback();
    this.connected=false;
    this.opts={...this.opts,sessionId};
    await this.connect();
  }

  stop() {
    this.clearReply();
    try {
      this.ws?.close();
    } catch {
      /* ignore */
    }
    this.ws = null;
    this.stopPlayback();
    this.proc?.disconnect();
    this.proc = null;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    this.ctx?.close().catch(() => undefined);
    this.ctx = null;
    this.connected = false;
    this.emitState();
  }

  sendText(text: string) {
    if (this.ws?.readyState !== WebSocket.OPEN) return;
    if (this.ctx && this.ctx.state === "suspended") this.ctx.resume().catch(() => undefined);
    this.stopPlayback();
    this.lastSpeechAt = performance.now();
    this.lastInputKind = 'text';
    this.awaitingReply = true;
    this.setThinking(true);
    this.ws.send(JSON.stringify({ type: "text", text }));
  }

  /** Send a system note (e.g. greet the worker); Bolo responds by voice. */
  sendContext(text: string) {
    if (this.ws?.readyState !== WebSocket.OPEN) return;
    this.lastInputKind='context';
    this.ws.send(JSON.stringify({ type: "context", text }));
  }

  private emitState() {
    this.opts.onState?.({ connected: this.connected, listening: !!this.proc, speaking: this.speaking, thinking:this.thinking });
  }

  private setThinking(value:boolean){if(this.thinking===value)return;this.thinking=value;this.emitState();}
  private clearReply(){if(this.replyTimer)clearTimeout(this.replyTimer);this.replyTimer=null;this.setThinking(false);}

  private startMic() {
    if (!this.ctx || !this.stream) return;
    const source = this.ctx.createMediaStreamSource(this.stream);
    const proc = this.ctx.createScriptProcessor(2048, 1, 1);
    const inRate = this.ctx.sampleRate;
    let pending: number[] = [];
    const frameSamples = 1600; // 100 ms at 16 kHz

    proc.onaudioprocess = (e) => {
      const input = e.inputBuffer.getChannelData(0);
      let sum = 0;
      for (let i = 0; i < input.length; i++) sum += input[i] * input[i];
      const rms = Math.sqrt(sum / input.length);
      const loud = rms > SPEECH_RMS;
      if (loud) {
        if(this.lastSpeechAt===null || performance.now()-this.lastSpeechAt>600 || this.lastInputKind!=='audio')this.speechTurnId=crypto.randomUUID();
        this.lastInputKind='audio';
        this.loudFrames++;
        this.setThinking(false);
        if(this.replyTimer)clearTimeout(this.replyTimer);
        this.replyTimer=setTimeout(()=>{if(this.awaitingReply&&this.connected&&!this.speaking)this.setThinking(true);},450);
        this.lastSpeechAt = performance.now();
        this.awaitingReply = true;
        if (this.speaking && this.loudFrames >= BARGE_IN_FRAMES) {
          this.stopPlayback();
          this.opts.onEvent({ type: "barge_in" });
        }
      } else {
        this.loudFrames = 0;
      }

      const ratio = inRate / 16000;
      for (let i = 0; i < Math.floor(input.length / ratio); i++) {
        const s = Math.max(-1, Math.min(1, input[Math.floor(i * ratio)]));
        pending.push(s < 0 ? s * 0x8000 : s * 0x7fff);
      }
      while (pending.length >= frameSamples) {
        const chunk = Int16Array.from(pending.slice(0, frameSamples));
        pending = pending.slice(frameSamples);
        this.sendPcm(chunk);
      }
    };
    source.connect(proc);
    proc.connect(this.ctx.destination);
    this.proc = proc;
    this.emitState();
  }

  private sendPcm(chunk: Int16Array) {
    if (this.ws?.readyState !== WebSocket.OPEN) return;
    const bytes = new Uint8Array(chunk.buffer);
    let bin = "";
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    this.ws.send(JSON.stringify({ type: "audio_pcm16", data: btoa(bin) }));
  }

  private onMessage(ev: MessageEvent) {
    let e: AgentEvent;
    try {
      e = JSON.parse(ev.data);
    } catch {
      return;
    }
    if (e.type === "audio_pcm24") {
      if (this.background) this.missedReply = true;
      this.clearReply();
      const sinceSpeech = this.lastSpeechAt !== null ? performance.now() - this.lastSpeechAt : 0;
      const playback=this.play(e.data);
      // Only scheduled audio establishes an audible response.
      if (playback!=null && this.awaitingReply && this.lastSpeechAt !== null && sinceSpeech >= 150) {
        const ms = Math.round(sinceSpeech);
        this.awaitingReply = false;
        this.latencies.push(ms);
        const sorted = [...this.latencies].sort((a, b) => a - b);
        const p = (q: number) => sorted[Math.min(sorted.length - 1, Math.round(q * (sorted.length - 1)))];
        this.opts.onEvent({ type: "latency", last_ms: ms, p50_ms: p(0.5), p95_ms: p(0.95), count: sorted.length, source: "browser", input_kind:this.lastInputKind });
      }
      if(playback!=null && this.lastInputKind==='audio' && this.lastSpeechAt!==null && sinceSpeech>=150 && !this.awaitingReply && this.speechTurnId){
        const milliseconds=Math.round(performance.now()-this.lastSpeechAt+playback);
        const turn_id=this.speechTurnId;this.speechTurnId='';
        void fetch('/api/competition-evidence/device-voice',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({turn_id,session_id:this.opts.sessionId,milliseconds,language:this.opts.language})}).catch(()=>undefined);
      }
      return;
    }
    if (e.type === "agent_ready") {
      this.connected = true;
      this.emitState();
    }
    if (e.type === "reconnecting" || e.type === "error") {
      this.connected = false;
      this.emitState();
    }
    if (e.type === "tool_call") this.setThinking(true);
    if (["turn_complete","interrupted","error","reconnecting"].includes(e.type)) this.clearReply();
    if (e.type === "interrupted") this.stopPlayback();
    this.opts.onEvent(e.type==='tool_call'?{...e,client_speech_end_ms:this.lastInputKind==='audio'?this.lastSpeechAt:null}:e);
  }

  private play(b64: string) {
    if (!this.ctx || this.background) return;
    if (this.ctx.state !== "running") {
      this.stopPlayback();
      if(!this.audioBlocked){this.audioBlocked=true;this.opts.onEvent({type:"audio_blocked"});}
      return null;
    }
    const bin = atob(b64);
    const pcm = new Int16Array(bin.length / 2);
    for (let i = 0; i < pcm.length; i++) {
      const lo = bin.charCodeAt(i * 2);
      const hi = bin.charCodeAt(i * 2 + 1);
      let v = (hi << 8) | lo;
      if (v >= 0x8000) v -= 0x10000;
      pcm[i] = v;
    }
    const buf = this.ctx.createBuffer(1, pcm.length, 24000);
    const ch = buf.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 0x8000;
    const src = this.ctx.createBufferSource();
    src.buffer = buf;
    src.connect(this.ctx.destination);
    const startAt = Math.max(this.ctx.currentTime + 0.02, this.playHead);
    src.start(startAt);
    const playbackDelayMs=Math.max(0,(startAt-this.ctx.currentTime)*1000);
    this.playHead = startAt + buf.duration;
    this.sources.push(src);
    this.speaking = true;
    this.emitState();
    src.onended = () => {
      this.sources = this.sources.filter((s) => s !== src);
      if (this.sources.length === 0) {
        this.speaking = false;
        this.emitState();
      }
    };
    return playbackDelayMs;
  }

  private stopPlayback() {
    for (const s of this.sources) {
      try {
        s.stop();
      } catch {
        /* already stopped */
      }
    }
    this.sources = [];
    this.playHead = 0;
    if (this.speaking) {
      this.speaking = false;
      this.emitState();
    }
  }
}
