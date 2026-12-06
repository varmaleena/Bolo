import PhoneFrame from "./PhoneFrame";
import ConnectedERP from "./ConnectedERP";
import { managerCopy } from "./managerCopy";
import { workerFlowCopy } from "./workerFlowCopy";
import { uiLanguage } from "./uiLanguage";
import { useMembership } from "./useIdentity";
import { uiText } from "./uiLanguage";
import NotificationCenter from "./NotificationCenter";
import { useEffect, useRef, useState } from "react";
import { type WorkspaceContext } from "./uiState";
import App from "./App";
import JudgeView from "./JudgeView";
import { IconBolo } from "./icons";
import OrganizationAdmin from "./OrganizationAdmin";
import { AccountMenu } from "./IdentityGate";
import { getIdentity, getMembership, roleHome } from "./identity";

type Page = "home" | "worker" | "workspace" | "manager" | "erp" | "organization" | "connectedErp";
const screens: { id: Page; path: string; label: string }[] = [
  { id: "worker", path: "/worker", label: "Worker" },
  { id: "manager", path: "/manager", label: "Manager" },
  { id: "connectedErp", path: "/connected-erp", label: "Company ERP" },
  { id: "organization", path: "/organization", label: "Organization" },
];
function currentPage(): Page {
  if (window.location.pathname === "/workspace") return "workspace";
  if (window.location.pathname === "/erp") return "connectedErp";
  if (window.location.pathname === "/judge") return "workspace";
  if (window.location.pathname === "/demo") return "worker";
  return screens.find(screen => screen.path === window.location.pathname)?.id || "home";
}
export default function Workspace() {
  const [page, setPage] = useState<Page>(currentPage);
  const [appPage, setAppPage] = useState<"home" | "worker" | "manager">(page === "workspace" || page === "erp" || page === "organization" || page === "connectedErp" ? "home" : page);
  const [menuOpen, setMenuOpen] = useState(false);
  const [context, setContext] = useState<WorkspaceContext>({ worker: "", organization: "", managerSignedIn: false, pending: 0, taskId: null, taskStatus: "No active task", connected: false });
  const menuButton = useRef<HTMLButtonElement>(null);
  const sidebar = useRef<HTMLElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const firstRender = useRef(true);
  useEffect(()=>{
    const viewport=window.visualViewport;
    const update=()=>{if(viewport&&viewport.scale!==1)return;document.documentElement.style.setProperty('--workspace-height',`${viewport?.height||window.innerHeight}px`);};
    update();viewport?.addEventListener('resize',update);window.addEventListener('resize',update);
    return()=>{viewport?.removeEventListener('resize',update);window.removeEventListener('resize',update);document.documentElement.style.removeProperty('--workspace-height');};
  },[]);
  const member = useMembership();
  const text=uiText(member?.language);
  const screenLabel=(id:Page)=>id === "connectedErp" ? "Company ERP" : text[id];
  const taskLabel=()=>{const value=context.taskStatus.toLowerCase();const copy=managerCopy(member?.language);const flow=workerFlowCopy[uiLanguage(member?.language)];
    if(/review required|awaiting.confirm/.test(value))return flow.steps[2];
    if(/pending|awaiting.approval/.test(value))return flow.pending;
    if(/complet|done/.test(value))return flow.done;
    if(/queue|running|process|submitted/.test(value))return flow.processing;
    if(/reject/.test(value))return copy.rejected;
    if(/fail|blocked/.test(value))return copy.failed;
    if(/cancel|undone/.test(value))return copy.cancelled;
    return context.taskStatus;
  };
  const visibleScreens = screens.filter(screen => !member || (screen.id === "worker" ? member.access_role === "employee" : screen.id === "organization" ? ["owner", "admin"].includes(member.access_role) : member.access_role !== "employee"));
  useEffect(() => { if (member && page === "worker" && member.access_role !== "employee") window.location.replace(roleHome(member.access_role)); }, [page, member?.access_role]);
  useEffect(() => {
    if (firstRender.current) { firstRender.current = false; return; }
    content.current?.focus();
  }, [page]);
  useEffect(() => {
    if (!menuOpen) return;
    const panel = sidebar.current;
    const focusable = () => Array.from(panel?.querySelectorAll<HTMLElement>('a[href], button:not([disabled])') || []);
    focusable()[0]?.focus();
    const keydown = (event: KeyboardEvent) => {
      if (event.key === "Escape") { setMenuOpen(false); menuButton.current?.focus(); }
      if (event.key === "Tab") {
        const items = focusable();
        const first = items[0], last = items[items.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
      }
    };
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    document.addEventListener("keydown", keydown);
    const resize = () => { if (window.innerWidth > 760) setMenuOpen(false); };
    window.addEventListener("resize", resize);
    return () => { document.body.style.overflow = previousOverflow; document.removeEventListener("keydown", keydown); window.removeEventListener("resize", resize); };
  }, [menuOpen]);
  function show(next: Page) {
    setPage(next);
    setMenuOpen(false);
    if (next !== "workspace" && next !== "erp" && next !== "organization" && next !== "connectedErp") setAppPage(next);
  }
  function navigate(next: Page) {
    if (page === "home" || next === "home") { window.location.assign(screens.find(screen => screen.id === next)?.path || "/"); return; }
    if (next === page) return;
    const path = screens.find(screen => screen.id === next)?.path || "/";
    window.history.pushState({}, "", path + window.location.search);
    show(next);
  }
  useEffect(() => {
    const onPopState = () => show(currentPage());
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);
  useEffect(() => {
    document.title = `${screenLabel(page)} · Bolo`;
  }, [page, member?.language]);
  if (member && page !== "home" && !visibleScreens.some(screen => screen.id === page)) return <main className="identity-page"><section className="identity-card"><h1>Open your workspace.</h1><p>Your account has a dedicated workspace for your role.</p><a className="btn-primary" href={roleHome(member.access_role)}>Continue</a></section></main>;
  return <div className={`screen-layout ${page === "home" ? "screen-home" : ""}`}>
    {page !== "home" && <>
    <button ref={menuButton} className="screen-menu btn-outline" aria-expanded={menuOpen} aria-controls="screen-navigation" onClick={() => setMenuOpen(!menuOpen)}>{text.screens}</button>
    {menuOpen && <button className="screen-backdrop" aria-label={text.close} onClick={() => { setMenuOpen(false); menuButton.current?.focus(); }} />}
    <aside ref={sidebar} id="screen-navigation" className={`screen-sidebar ${menuOpen ? "open" : ""}`}>
      <a className="brand-row" href="/" onClick={event => { event.preventDefault(); navigate("home"); }} aria-label="Bolo home">
        <span className="logo-mark"><IconBolo /></span><span className="brand-name">Bolo</span>
      </a>
      <button className="screen-close btn-outline" onClick={() => { setMenuOpen(false); menuButton.current?.focus(); }}>{text.close}</button>
      {(getIdentity()?.organization?.name || context.organization) && <div className="sidebar-context"><strong>{getIdentity()?.organization?.name || context.organization}</strong></div>}
      <nav aria-label={text.screens}>
        {visibleScreens.map(screen => <a key={screen.id} href={screen.path} className={`screen-link ${page === screen.id ? "active" : ""}`} aria-current={page === screen.id ? "page" : undefined} onClick={event => {
          if (!event.ctrlKey && !event.metaKey && !event.shiftKey && event.button === 0) {
            event.preventDefault(); navigate(screen.id);
          }
        }}>{screenLabel(screen.id)}{screen.id === "manager" && context.pending > 0 && <span className="nav-count" aria-label={`${context.pending} pending approvals`}>{context.pending}</span>}</a>)}
      </nav>
      {context.taskId && <div className="sidebar-task" aria-live="polite"><strong>{text.currentTask}</strong><span>{taskLabel()}</span><small>{context.taskId}</small><button className="btn-outline" onClick={() => {if(member?.access_role==='employee'){setMenuOpen(false);navigate('worker');requestAnimationFrame(()=>{document.querySelector('.chat-confirm-card')?.scrollIntoView({block:'center'});document.querySelector<HTMLElement>('.chat-confirm-card button')?.focus({preventScroll:true});});}else navigate('workspace');}}>{context.taskStatus === "Review required" ? text.review : text.activity}</button></div>}
      <NotificationCenter />
      <AccountMenu />
    </aside>
    </>}
    <div className="screen-content" ref={content} tabIndex={-1} aria-label={screenLabel(page)}>
      {(page === "home" || page === "manager") && <App page={page} onNavigate={navigate} onContext={setContext} />}
      {page === "worker" && <div className="regular-device-stage"><PhoneFrame><App page="worker" onNavigate={navigate} onContext={setContext} /></PhoneFrame></div>}
      {page === "connectedErp" && <ConnectedERP />}
      {page === "organization" && <OrganizationAdmin />}
      {page === "workspace" && <JudgeView onStartTask={() => navigate("worker")} />}
    </div>
  </div>;
}
