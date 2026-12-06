// Several signed-in accounts in one browser (the side-by-side /demo screen, shared dock devices).
// A panel's slot comes from its frame name (kept across navigations inside that frame) or ?slot=N. The server then
// reads the matching session cookie; every account still signs in normally. Without a slot nothing changes.

const demoMode = window.name.startsWith("bolo-demo-") || new URLSearchParams(window.location.search).get("demo") === "1";
const fromName = /^bolo-(?:demo-)?slot-([1-4])$/.exec(window.name)?.[1];
const fromUrl = new URLSearchParams(window.location.search).get("slot");
export const sessionSlot: string | null = fromName || (fromUrl && /^[1-4]$/.test(fromUrl) ? fromUrl : null);

function sameOrigin(url: string) {
  try { return new URL(url, window.location.href).origin === window.location.origin; } catch { return false; }
}

export function withSlot(url: string): string {
  if (!sessionSlot || !sameOrigin(url)) return url;
  const u = new URL(url, window.location.href);
  if (!u.pathname.startsWith("/api/") && !u.pathname.startsWith("/ws/")) return url;
  u.searchParams.set("bolo_slot", sessionSlot);
  if (demoMode) u.searchParams.set("bolo_demo", "1");
  return u.origin === window.location.origin && url.startsWith("/") ? u.pathname + u.search + u.hash : u.toString();
}

if (sessionSlot) {
  const slot = sessionSlot;
  window.name = demoMode ? `bolo-demo-slot-${slot}` : `bolo-slot-${slot}`;
  if (window.top !== window) document.documentElement.classList.add("in-phone-frame");

  const nativeFetch = window.fetch.bind(window);
  window.fetch = (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    if (!sameOrigin(url)) return nativeFetch(input, init);
    const headers = new Headers(init?.headers ?? (input instanceof Request ? input.headers : undefined));
    headers.set("X-Bolo-Slot", slot);
    if (demoMode) headers.set("X-Bolo-Demo", "1");
    return nativeFetch(input, { ...init, headers });
  };

  const NativeWebSocket = window.WebSocket;
  class SlotWebSocket extends NativeWebSocket {
    constructor(url: string | URL, protocols?: string | string[]) {
      const u = new URL(String(url), window.location.href);
      if (u.host === window.location.host) { u.searchParams.set("bolo_slot", slot); if (demoMode) u.searchParams.set("bolo_demo","1"); }
      super(u.toString(), protocols);
    }
  }
  window.WebSocket = SlotWebSocket as unknown as typeof WebSocket;

  // Images, PDFs and downloads are plain browser requests without headers: add the slot to their API links.
  const fix = (el: Element) => {
    for (const attr of ["src", "href"]) {
      const value = el.getAttribute(attr);
      if (value && (value.startsWith("/api/") || value.startsWith(window.location.origin + "/api/")) && !value.includes("bolo_slot=")) {
        el.setAttribute(attr, withSlot(value));
      }
    }
  };
  const scan = (root: ParentNode) => root.querySelectorAll("img[src], a[href], iframe[src], embed[src], object[data]").forEach(fix);
  new MutationObserver((records) => {
    for (const r of records) {
      if (r.type === "attributes" && r.target instanceof Element) fix(r.target);
      r.addedNodes.forEach((n) => { if (n instanceof Element) { fix(n); scan(n); } });
    }
  }).observe(document.documentElement, { subtree: true, childList: true, attributes: true, attributeFilter: ["src", "href"] });
  document.addEventListener("DOMContentLoaded", () => scan(document));
}
