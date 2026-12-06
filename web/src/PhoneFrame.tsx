import { useEffect, useRef, useState, type ReactNode } from "react";
function useClock() {
  const fmt = () => new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit", hour12: false });
  const [now, setNow] = useState(fmt);
  useEffect(() => { const t = window.setInterval(() => setNow(fmt()), 15000); return () => window.clearInterval(t); }, []);
  return now;
}

/** A phone body around a real screen: bezel, Dynamic Island, status bar, home indicator. */
// Shared 390 × 820 device presentation. Scale the device to fit rather than squeezing its contents.
const PHONE_W = 415;
const PHONE_H = 874;

export default function PhoneFrame({ children }: { children: ReactNode }) {
  const time = useClock();
  const box = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const fit = () => setScale(Math.min(1, (el.clientHeight - 8) / PHONE_H, (el.clientWidth - 8) / PHONE_W));
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return (
    <div className="phone-fit" ref={box}>
    <div className="phone" style={{ ["--phone-scale" as string]: Math.max(scale, 0.1) }}>
      <span className="phone-btn phone-btn-action" /><span className="phone-btn phone-btn-vol1" /><span className="phone-btn phone-btn-vol2" /><span className="phone-btn phone-btn-power" />
      <div className="phone-screen">
        <div className="phone-status" aria-hidden="true">
          <span className="phone-time">{time}</span>
          <span className="phone-island" />
          <span className="phone-icons">
            <svg width="17" height="11" viewBox="0 0 17 11"><rect x="0" y="7" width="3" height="4" rx="1" /><rect x="4.5" y="5" width="3" height="6" rx="1" /><rect x="9" y="2.5" width="3" height="8.5" rx="1" /><rect x="13.5" y="0" width="3" height="11" rx="1" /></svg>
            <svg width="15" height="11" viewBox="0 0 15 11"><path d="M7.5 2.2c2.2 0 4.2.8 5.7 2.2l1.1-1.1A9.6 9.6 0 0 0 7.5.6 9.6 9.6 0 0 0 .7 3.3l1.1 1.1a8 8 0 0 1 5.7-2.2Zm0 3.2c1.3 0 2.5.5 3.4 1.3l1.1-1.1a6.4 6.4 0 0 0-9 0l1.1 1.1c.9-.8 2.1-1.3 3.4-1.3Zm0 3.2c-.5 0-1 .2-1.3.5L7.5 10.4l1.3-1.3a1.8 1.8 0 0 0-1.3-.5Z" /></svg>
            <svg width="26" height="12" viewBox="0 0 26 12"><rect x=".5" y=".5" width="22" height="11" rx="3.5" fill="none" stroke="currentColor" opacity=".4" /><rect x="2" y="2" width="17" height="8" rx="2" /><path d="M24 4v4a2 2 0 0 0 0-4Z" opacity=".5" /></svg>
          </span>
        </div>
        <div className="phone-app">{children}</div>
        <div className="phone-home" aria-hidden="true"><span /></div>
      </div>
    </div>
    </div>
  );
}
