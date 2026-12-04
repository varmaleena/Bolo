# Bolo voice end-to-end report

Generated 2026-11-30 21:40 by `eval/voice_e2e.py` against the live gateway (Gemini Live native audio on Vertex AI).
Worker speech is Gemini-synthesized audio streamed in real time; noise is synthetic dock noise (rumble, hiss, 100 Hz hum) mixed at the stated SNR.

- Scenarios passed: 1/1
- Voice latency (end of speech → first reply audio, gateway-measured): p50 2840 ms, p95 3910 ms, n=3
- Barge-in turns where Bolo stopped speaking: 2

## hero (Hinglish, SNR 10.0 dB) — PASS
Task task-1d82c04b → done

| Worker said | Heard | Tools | Bolo replied | Latency | Interrupted |
|---|---|---|---|---:|---|
| Sharma Traders ka maal aaya hai, pachees carton, teen damaged hain. | Sharma traders ka maal aaya hai. 25 carton teen damaged hai. | submit_task | Sharma Traders: | 3910 |  |
| Ruko, pachees nahi, atthaees carton. | रुको 25 नहीं 28 कार्टन। | apply_correction | 25 carton aaye, 3 damaged, claim ₹12,600. Confirm?Sharma Traders: 28 carton aaye, 3 damaged, claim ₹12,600. | 2565 | yes |
| Haan, theek hai, confirm. | हां, ठीक है कंथार। | confirm | Confirm?Main ise | 2840 | yes |
| [manager approves] |  | — | Maine entry kar di hai. Damage claim ke liye Priya manager ko notify kar diya hai. | — |  |
