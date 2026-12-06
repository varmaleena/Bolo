import AuthLayout from "./AuthLayout";
import { IconBolo } from "./icons";
import { useMembership } from "./useIdentity";
import { uiText, accessLabel, jobLabel } from "./uiLanguage";
import { updateMemberProfile } from "./identity";
import { voiceCopy, type VoiceLanguage } from "./voiceCopy";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { ConfirmationResult, RecaptchaVerifier } from "firebase/auth";
import { getIdentity, getMembership, identityAPI, roleHome, signInDestination, setIdentity, signOutToHome, signedOutHistoryRestore, SIGNED_OUT_KEY, type Identity } from "./identity";
import "./identity.css";

export default function IdentityGate({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<any>(null);
  const [profile, setProfile] = useState<Identity | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  const [mode, setMode] = useState<"employee" | "organization">("employee");
  const [phone, setPhone] = useState("+91 ");
  // India is the default country: a 10-digit mobile number (or one starting with 0 or 91) becomes +91XXXXXXXXXX.
  const e164 = (value: string) => {
    const digits = value.replace(/[^\d+]/g, "");
    if (digits.startsWith("+")) return digits;
    const plain = digits.replace(/^0/, "");
    return plain.length === 10 ? "+91" + plain : plain.length === 12 && plain.startsWith("91") ? "+" + plain : "+" + plain;
  };
  const [code, setCode] = useState("");
  const [remember, setRemember] = useState(true);
  const [confirmation, setConfirmation] = useState<ConfirmationResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [company, setCompany] = useState("");
  const [name, setName] = useState("");
  const [invite, setInvite] = useState(() => new URLSearchParams(location.search).get("invite") || "");
  const verifier = useRef<RecaptchaVerifier | null>(null);
  const load = async () => { const me = await identityAPI("me"); setIdentity(me); setProfile(me); return me as Identity; };
  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        const result = await identityAPI("config");
        if (!mounted) return;
        setConfig(result);
        if (result.enabled) {
          try { const me = await identityAPI("me"); if (mounted) { setIdentity(me); setProfile(me); } }
          catch(e) {if(mounted && (e as {status?:number}).status===401 && signedOutHistoryRestore()) location.replace('/');}
        }
      } catch { if (mounted) setError("Bolo could not connect. Refresh to retry."); }
      finally { if (mounted) setLoaded(true); }
    })();
    return () => { mounted = false; verifier.current?.clear(); };
  }, []);
  useEffect(() => {
    if (profile?.tenant_id && profile.memberships.some(row => row.tenant_id === profile.tenant_id) && location.pathname === "/login" && !invite) location.replace(signInDestination(profile.memberships.find(row => row.tenant_id === profile.tenant_id)?.access_role, new URLSearchParams(location.search).get("returnTo")));
  }, [profile, invite]);
  useEffect(() => {
    if (!profile) return;
    let active = true;
    const check = async (restored = false) => {
      if(restored) setLoaded(false);
      try {
        const me=await identityAPI("me");
        if(active) {setIdentity(me);setProfile(me);}
      }
      catch (e) {
        if (!active) return;
        if ((e as { status?: number }).status === 401) {
          setIdentity(null); setProfile(null);
          if(restored) location.replace('/');
          else setError("Your session ended. Please sign in again.");
        } else if(restored) {setProfile(null);setError("Bolo could not verify your session. Refresh to reconnect.");}
      } finally {if(active && restored)setLoaded(true);}
    };
    const focus=()=>void check();
    const restored=(event:PageTransitionEvent)=>{if(event.persisted)void check(true);};
    const signedOut=(event:StorageEvent)=>{
      if(event.key===SIGNED_OUT_KEY && !profile.organization?.demo_sandbox) {setIdentity(null);setProfile(null);location.replace('/');}
    };
    const timer = window.setInterval(focus, 60000);
    window.addEventListener("focus", focus);
    window.addEventListener("pageshow", restored);
    window.addEventListener("storage", signedOut);
    return () => { active = false; clearInterval(timer); window.removeEventListener("focus", focus); window.removeEventListener("pageshow",restored);window.removeEventListener("storage",signedOut); };
  }, [profile]);
  async function run(action: () => Promise<void>) {
    setBusy(true); setError("");
    try { await action(); } catch (e) {
      const messages: Record<string, string> = {
        "auth/invalid-phone-number": "Enter your phone number with its country code, for example +91.",
        "auth/invalid-verification-code": "That code did not match. Check the SMS and try again.",
        "auth/code-expired": "Your verification code expired. Request a new code.",
        "auth/too-many-requests": "Too many attempts. Please wait before trying again.",
        "auth/quota-exceeded": "SMS sign-in is temporarily unavailable. Contact your administrator.",
        "auth/popup-closed-by-user": "Google sign-in was closed. You can try again.",
        "auth/popup-blocked": "Allow the Google sign-in popup in your browser and try again.",
        "auth/unauthorized-domain": "This website address has not been authorized for sign-in.",
      };
      setError(messages[(e as { code?: string }).code || ""] || (e instanceof Error ? e.message : "Please try again."));
    }
    finally { setBusy(false); }
  }
  async function auth() {
    const { initializeApp, getApps } = await import("firebase/app");
    const { getAuth, setPersistence, inMemoryPersistence } = await import("firebase/auth");
    const app = getApps()[0] || initializeApp(config.firebase);
    const result = getAuth(app);
    await setPersistence(result, inMemoryPersistence);
    return result;
  }
  async function establish(user: { getIdToken: () => Promise<string> }) {
    const { signOut } = await import("firebase/auth");
    await identityAPI("login", { id_token: await user.getIdToken(), remember });
    await signOut(await auth());
    await load();
  }
  async function googleSignIn() {
    const { signInWithPopup, GoogleAuthProvider } = await import("firebase/auth");
    const result = await signInWithPopup(await auth(), new GoogleAuthProvider());
    await establish(result.user);
  }
  function invitationForm() {
    return <form onSubmit={event => { event.preventDefault(); void run(async () => {
      const token = invite.includes("invite=") ? new URL(invite, location.origin).searchParams.get("invite") : invite.trim();
      await identityAPI("invitations/accept", { token });
      setInvite("");
      const me = await load();
      location.replace(roleHome(me.memberships.find(row => row.tenant_id === me.tenant_id)?.access_role));
    }); }}><label>Invitation link or code<input required placeholder="Paste the invitation from your manager" value={invite} onChange={event => setInvite(event.target.value)} /></label><button className="btn-primary" disabled={busy}>{busy ? "Joining…" : "Join your company"}</button></form>;
  }
  if (!loaded) return <main className="identity-page"><p role="status">Opening your workspace…</p></main>;
  if (config && !config.enabled) return children;
  if (!invite && profile?.tenant_id && profile.memberships.some(row => row.tenant_id === profile.tenant_id)) return children;
  return <AuthLayout><main className="identity-page"><a className="identity-brand" href="/"><span className="logo-mark"><IconBolo/></span> Bolo</a><section className="identity-card">
    <span className="identity-eyebrow">YOUR VOICE. YOUR WORKSPACE.</span>
    <h1>{profile ? profile.user.email ? "Set up your organization." : "Join your company." : "Welcome to Bolo."}</h1>
    <p>{profile ? profile.user.email ? "Create your company workspace, then invite your employees." : "Your phone number is verified. Your manager needs to invite you before you can access your company’s workspace." : "Sign in once. Get back to work with your voice."}</p>
    {error && <p className="identity-error" role="alert">{error}</p>}
    {!profile ? <>
      <div className="identity-segments" aria-label="Sign-in type">{(["employee", "organization"] as const).map(value => <button key={value} aria-pressed={mode === value} onClick={() => { setMode(value); setError(""); }}>{value === "employee" ? "Employee" : "Organization"}</button>)}</div>
      {!config?.configured && <div className="identity-notice" role="status">Sign-in is being configured. Ask your organization administrator to connect Firebase phone and Google authentication.</div>}
      <form onSubmit={event => { event.preventDefault(); void run(async () => {
        const { RecaptchaVerifier, signInWithPhoneNumber } = await import("firebase/auth");
        if (mode === "organization") { await googleSignIn(); }
        else if (confirmation) { const result = await confirmation.confirm(code); await establish(result.user); }
        else { const instance = await auth(); verifier.current?.clear(); verifier.current = new RecaptchaVerifier(instance, "phone-recaptcha", { size: "normal" }); setConfirmation(await signInWithPhoneNumber(instance, e164(phone), verifier.current)); }
      }); }}>
        {mode === "employee" && <label>{confirmation ? "Verification code" : "Phone number"}<input required autoComplete={confirmation ? "one-time-code" : "tel"} type="tel" inputMode={confirmation ? "numeric" : "tel"} placeholder={confirmation ? "Enter the SMS code" : "+91 98765 43210"} value={confirmation ? code : phone} onChange={event => confirmation ? setCode(event.target.value) : setPhone(event.target.value)} /></label>}
        <label className="identity-check"><input type="checkbox" checked={remember} onChange={event => setRemember(event.target.checked)} />Remember this personal device</label>
        <small>Leave unchecked on a shared device.</small>
        {mode === "employee" && <div id="phone-recaptcha" />}
        <button className="btn-primary" disabled={busy || !config?.configured}>{busy ? "Please wait…" : mode === "organization" ? "Continue with Google" : confirmation ? "Verify and continue" : "Send verification code"}</button>
        {confirmation && mode === "employee" && <button type="button" className="btn-outline" disabled={busy} onClick={() => { setConfirmation(null); setCode(""); verifier.current?.clear(); }}>Use a different number</button>}
      </form>
    </> : <>
      {profile.memberships.map(row => <button key={row.tenant_id} className="btn-outline" disabled={busy} onClick={() => void run(async () => { await identityAPI("organization", { tenant_id: row.tenant_id }); setInvite(""); await load(); })}>Open organization · {row.name}</button>)}
      {profile.user.email ? <>
        <form onSubmit={event => { event.preventDefault(); void run(async () => { await identityAPI("organizations", { name: company, display_name: name }); setInvite(""); history.replaceState({}, "", "/organization"); await load(); }); }}><label>Your name<input required autoComplete="name" value={name} onChange={event => setName(event.target.value)} /></label><label>Organization name<input required minLength={2} autoComplete="organization" value={company} onChange={event => setCompany(event.target.value)} /></label><button className="btn-primary" disabled={busy}>Create organization</button></form>
        <details className="identity-join-option" open={Boolean(invite)}><summary>Invited to an existing company?</summary>{invitationForm()}</details>
      </> : <>
        {invitationForm()}
        <p className="identity-help">No invitation yet? Ask your manager to invite the phone number you used to sign in.</p>
        <div className="identity-owner-option"><h2>Setting up Bolo for your company?</h2><p>Continue with Google to create your organization and invite employees.</p><button className="btn-outline" disabled={busy || !config?.configured} onClick={() => void run(googleSignIn)}>Set up a company with Google</button></div>
      </>}
      <button className="btn-outline" disabled={busy} onClick={() => void run(signOutToHome)}>Sign out</button>
    </>}
  </section><p className="identity-footnote">Your organization controls access to its workspace.</p></main></AuthLayout>;
}

export function AccountMenu() {
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const profile = getIdentity(); const member = useMembership();
  const text=uiText(member?.language);
  if (!profile) return null;
  if (profile.organization?.demo_sandbox) return <div className="identity-account"><strong>{member?.name}</strong><small>Isolated demo role</small></div>;
  return <div className="identity-account"><strong>{member?.name}</strong><small>{accessLabel(member?.access_role,member?.language)}</small><span className="account-job">{jobLabel(member?.job_role,member?.language)}</span>
    {member?.name && <label className="account-language">{(voiceCopy[member.language as VoiceLanguage] || voiceCopy.English).language}<select value={member.language} disabled={busy} onChange={async event=>{const language=event.target.value;setBusy(true);setError("");try{await identityAPI("profile",{name:member.name,language},"PATCH");updateMemberProfile({language});}catch{setError((voiceCopy[member.language as VoiceLanguage] || voiceCopy.English).retry);}finally{setBusy(false);}}}>{(['English','Hinglish','हिंदी','తెలుగు','தமிழ்'] as const).map(language=><option key={language} value={language}>{language}</option>)}</select></label>}
    {error && <p role="alert">{error}</p>}<button className="btn-outline" disabled={busy} onClick={async () => { setBusy(true);setError("");try { await signOutToHome(); } catch {setError(text.signOutError);setBusy(false);} }}>{text.signOut}</button></div>;
}
