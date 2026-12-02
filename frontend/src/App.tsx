import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  BarChart3,
  Bell,
  BriefcaseBusiness,
  CheckCircle2,
  ChevronRight,
  CircleAlert,
  ClipboardList,
  Command,
  Eye,
  EyeOff,
  Layers3,
  LayoutDashboard,
  LoaderCircle,
  LogOut,
  Menu,
  Plus,
  Radio,
  RefreshCw,
  Settings2,
  ShieldCheck,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import { api, ApiError, stamp } from "./api";
import type {
  Brief,
  Case,
  Detail,
  Notice,
  Preferences,
  Report,
  Sources,
  User,
} from "./api";
import { AmbientArt, Banner, Brand, Briefing, Empty, Modal } from "./ui";
import { CaseDetail, CaseQueue, NewCase, SnapshotQueue } from "./CaseViews";
import { Analytics, ImportForm, Notifications, Settings } from "./Workspace";
import "./styles.css";

const navigation = [
  {
    name: "Overview",
    icon: LayoutDashboard,
    heading: "Operations overview",
    desc: "A live view of case ownership, aging, and your next actions.",
  },
  {
    name: "Case explorer",
    icon: BriefcaseBusiness,
    heading: "Case explorer",
    desc: "Search the queue, investigate updates, and confirm the next owner.",
  },
  {
    name: "Shift briefing",
    icon: ClipboardList,
    heading: "Shift briefing",
    desc: "Priorities, handoffs, and ownership changes for your shift.",
  },
  {
    name: "Analytics",
    icon: BarChart3,
    heading: "Workspace analytics",
    desc: "Understand workload distribution and where cases are waiting.",
  },
  {
    name: "Notifications",
    icon: Bell,
    heading: "Notifications",
    desc: "Stay current on actionable changes and ownership alerts.",
  },
  {
    name: "Settings",
    icon: Settings2,
    heading: "Workspace settings",
    desc: "Manage reminders, monitor data sources, and administer your workspace.",
  },
] as const;
type Page = (typeof navigation)[number]["name"];
type Data = {
  cases: Case[];
  brief: Brief;
  notices: Notice[];
  prefs: Preferences;
  sources: Sources;
  report: Report;
};
function Login({ onLogin }: { onLogin: (u: User) => void }) {
  const [username, u] = useState(""),
    [password, p] = useState(""),
    [visible, setVisible] = useState(false),
    [busy, b] = useState(""),
    [error, err] = useState("");
  async function enter(demo = false) {
    b(demo ? "demo" : "sign");
    err("");
    try {
      await api(
        demo ? "/demo" : "/login",
        "POST",
        demo ? undefined : { username, password },
      );
      onLogin(await api<User>("/me"));
    } catch (e) {
      err((e as Error).message);
    } finally {
      b("");
    }
  }
  return (
    <main className="login">
      <section className="login-story">
        <Brand />
        <AmbientArt />
        <div className="story">
          <div className="kicker light">
            <Radio size={15} /> CASE OPERATIONS PLATFORM
          </div>
          <h1>
            Every case.
            <br />A clear owner<span>.</span>
          </h1>
          <p>
            Know who owns the next action, what changed, and where to focus your
            shift.
          </p>
        </div>
        <div className="story-foot">
          <span className="pulse" /> OWNERSHIP INTELLIGENCE
        </div>
      </section>
      <section className="login-box">
        <div className="login-content">
          <div className="square">
            <Layers3 />
          </div>
          <div className="kicker">WORKSPACE ACCESS</div>
          <h2>Sign in to CueAI</h2>
          <p className="muted">Use your workspace account to open your case queue.</p>
          <form
            className="form"
            onSubmit={(e) => {
              e.preventDefault();
              void enter();
            }}
          >
            <label>
              Username
              <input
                autoComplete="username"
                required
                value={username}
                onChange={(e) => u(e.target.value)}
              />
            </label>
            <div className="password-field">
              <label htmlFor="login-password">Password</label>
              <input id="login-password"
                type={visible ? "text" : "password"}
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => p(e.target.value)}
              />
              <button type="button" className="password-toggle" aria-label="Show password"
                title={visible ? "Hide password" : "Show password"} aria-pressed={visible}
                onClick={() => setVisible(!visible)}>
                {visible ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
            {error && (
              <div role="alert" className="warning">
                {error}
              </div>
            )}
            <button disabled={!!busy} className="primary">
              {busy === "sign" ? "Signing in…" : "Sign in"}
              <ArrowRight size={16} />
            </button>
          </form>
          <div className="divider">OR EXPLORE</div>
          <button
            className="demo-btn"
            disabled={!!busy}
            onClick={() => void enter(true)}
          >
            <Sparkles size={16} />
            {busy === "demo" ? "Opening demo…" : "Launch demo workspace"}
            <ArrowRight size={16} />
          </button>
          <small className="demo-desc">
            <ShieldCheck size={14} />
            Private session · Synthetic cases only
          </small>
        </div>
      </section>
    </main>
  );
}
export default function App() {
  const [user, setUser] = useState<User | null | undefined>(undefined),
    [data, setData] = useState<Data | null>(null),
    [page, P] = useState<Page>("Overview"),
    [menu, m] = useState(false),
    [modal, M] = useState<null | "new" | "import" | "case">(null),
    [detail, D] = useState<Detail | null>(null),
    [busy, B] = useState(false),
    [error, E] = useState(""),
    [note, N] = useState(""),
    [loading, L] = useState(false),
    [authFail, F] = useState(false);
  const detailsRequest = useRef(0),
    refreshRequest = useRef(0),
    caseId = useRef<number | null>(null);
  const logout = useCallback(() => {
    window.history.replaceState(null, "", "/sign-in");
    refreshRequest.current++;
    detailsRequest.current++;
    caseId.current = null;
    setUser(null);
    setData(null);
    D(null);
    M(null);
    P("Overview");
    E("");
    N("");
    L(false);
    m(false);
  }, []);
  const auth = useCallback(async () => {
    F(false);
    setUser(undefined);
    try {
      setUser(await api<User>("/me"));
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) setUser(null);
      else {
        F(true);
        E((e as Error).message);
      }
    }
  }, []);
  useEffect(() => {
    if (window.location.pathname === "/sign-in") setUser(null);
    else void auth();
  }, [auth]);
  const refresh = useCallback(async () => {
    const req = ++refreshRequest.current;
    L(true);
    try {
      const [cases, brief, notices, prefs, sources, report] = await Promise.all(
        [
          api<Case[]>("/cases"),
          api<Brief>("/briefing"),
          api<Notice[]>("/notifications"),
          api<Preferences>("/preferences"),
          api<Sources>("/sources"),
          api<Report>("/analytics"),
        ],
      );
      if (req === refreshRequest.current) {
        setData({ cases, brief, notices, prefs, sources, report });
        if (caseId.current !== null && !cases.some(c => c.id === caseId.current)) {
          detailsRequest.current++;
          caseId.current = null;
          D(null);
          M(null);
        }
      }
    } catch (e) {
      if (req === refreshRequest.current) {
        if (e instanceof ApiError && e.status === 401) logout();
        else E((e as Error).message);
      }
    } finally {
      if (req === refreshRequest.current) L(false);
    }
  }, [logout]);
  useEffect(() => {
    if (!user) return;
    void refresh();
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void refresh();
    }, 60000);
    return () => clearInterval(timer);
  }, [user, refresh]);
  useEffect(() => {
    if (note) {
      const t = setTimeout(() => N(""), 4200);
      return () => clearTimeout(t);
    }
  }, [note]);
  async function loadDetail(id: number) {
    const req = ++detailsRequest.current;
    const result = await api<Detail>(`/cases/${id}`);
    if (req === detailsRequest.current && caseId.current === id) D(result);
  }
  async function open(id: number) {
    caseId.current = id;
    D(null);
    E("");
    M("case");
    try {
      await loadDetail(id);
    } catch (e) {
      if (caseId.current === id) E((e as Error).message);
    }
  }
  function close() {
    if (busy) return;
    caseId.current = null;
    detailsRequest.current++;
    M(null);
    D(null);
    E("");
  }
  async function run(job: () => Promise<unknown>, message: string) {
    if (busy) return false;
    B(true);
    E("");
    N("");
    try {
      await job();
      await refresh();
      if (caseId.current !== null) await loadDetail(caseId.current);
      N(message);
      return true;
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) logout();
      else E((e as Error).message);
      return false;
    } finally {
      B(false);
    }
  }
  function navigate(v: Page) {
    P(v);
    m(false);
    E("");
    window.scrollTo(0, 0);
  }
  if (user === undefined)
    return (
      <main className="splash">
        <Brand />
        {authFail ? (
          <>
            <p role="alert">{error}</p>
            <button className="subtle" onClick={() => void auth()}>
              Retry connection
            </button>
          </>
        ) : (
          <LoaderCircle className="spin" />
        )}
      </main>
    );
  if (!user)
    return (
      <Login
        onLogin={(u) => {
          window.history.replaceState(null, "", "/");
          E("");
          setUser(u);
        }}
      />
    );
  const previewId = new URLSearchParams(window.location.search).get("demoCase");
  if (user.role === "demo" && previewId !== null) {
    const record = data?.cases.find(c => String(c.id) === previewId);
    return (
      <main className="content">
        <section className="panel inset detail-intro">
          <div className="kicker">ServiceNow link preview · Demo</div>
          <h1>{record?.number ?? "Case preview"}</h1>
          <p>This is a local CueAI preview. No ServiceNow instance was contacted.</p>
          {record ? <>
            <h2>{record.title}</h2>
            <div className="detail-grid">
              <div><small>Product</small><strong>{record.product}</strong></div>
              <div><small>Priority</small><strong>{record.priority}</strong></div>
              <div><small>Status</small><strong>{record.status}</strong></div>
            </div>
            <p>{record.summary}</p>
          </> : <p role="status">{error || (data ? "This case is not in your active demo queue." : "Loading case…")}</p>}
          <a className="visit-case" href="/">Back to Overview</a>
        </section>
      </main>
    );
  }
  const activeNav = navigation.find((v) => v.name === page)!,
    unread = data?.notices.filter((n) => !n.is_read).length || 0;
  const navButtons = (items: (typeof navigation)[number][]) =>
    items.map(({ name, icon: Icon }) => (
      <button
        key={name}
        onClick={() => navigate(name)}
        aria-current={page === name ? "page" : undefined}
        className={"nav-link " + (page === name ? "selected" : "")}
      >
        <Icon size={18} />
        {name}
        {name === "Notifications" && unread > 0 && (
          <span className="nav-count">{unread}</span>
        )}
      </button>
    ));
  const errorBox = error && (
    <div className="warning" role="alert">
      <CircleAlert size={16} />
      <span>{error}</span>
      <button aria-label="Dismiss error" onClick={() => E("")}>
        <X size={14} />
      </button>
    </div>
  );
  return (
    <div className="shell">
      <a className="skip" href="#workspace">
        Skip to content
      </a>
      {menu && (
        <button
          aria-label="Close navigation"
          className="scrim"
          onClick={() => m(false)}
        />
      )}
      <aside className={"sidebar " + (menu ? "opened" : "")}>
        <div className="identity">
          <Brand />
          <small>OPERATIONS CONSOLE</small>
        </div>
        <div className="side-nav">
          <div className="nav-heading">WORKSPACE</div>
          {navButtons([...navigation.slice(0, 4)])}
          <div className="nav-heading manage">MANAGE</div>
          {navButtons([...navigation.slice(4)])}
        </div>
        <div className="side-foot">
          <div className="env-card">
            <span className="pulse" />
            <span>
              {user.role === "demo" ? "Demo environment" : "Local environment"}
            </span>
            <small>
              {user.role === "demo"
                ? "Private synthetic workspace"
                : "Authenticated workspace"}
            </small>
          </div>
          <div className="account">
            <span className="avatar">
              {user.username.slice(0, 2).toUpperCase()}
            </span>
            <div>
              <b>{user.username}</b>
              <small>{user.group_name || user.role}</small>
            </div>
            <button
              title="Sign out"
              aria-label="Sign out"
              disabled={busy}
              onClick={async () => {
                try {
                  await api("/logout", "POST");
                  logout();
                } catch (e) {
                  E((e as Error).message);
                }
              }}
            >
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </aside>
      <div className="work">
        <header className="top">
          <button
            className="mobile-nav icon-btn"
            aria-label="Open navigation"
            onClick={() => m(true)}
          >
            <Menu size={19} />
          </button>
          <Command size={15} />
          <span>Workspace</span>
          <ChevronRight size={12} />
          <b>{page}</b>
          <div className="top-right">
            {user.role === "demo" && <a className="signin-link" href="/sign-in">Sign in</a>}
            <span className="live">
              <i />
              {user.role === "demo" ? "Demo workspace" : "Local workspace"}
            </span>
            <button
              className="icon-btn bell"
              aria-label={`Notifications, ${unread} unread`}
              onClick={() => navigate("Notifications")}
            >
              <Bell size={17} />
              {unread > 0 && <i />}
            </button>
          </div>
        </header>
        <main id="workspace" className="content">
          <div className="page-head">
            <div>
              <div className="kicker">
                <span className="mini-line" />
                {page === "Settings"
                  ? "ADMINISTRATION"
                  : "OPERATIONS WORKSPACE"}
              </div>
              <h1>{activeNav.heading}</h1>
              <p>{activeNav.desc}</p>
            </div>
            <div className="actions">
              {["Overview", "Case explorer"].includes(page) ? (
                <>
                  <button
                    className="subtle"
                    onClick={() => {
                      E("");
                      M("import");
                    }}
                  >
                    <Upload size={15} />
                    Import
                  </button>
                  <button
                    className="primary"
                    onClick={() => {
                      E("");
                      M("new");
                    }}
                  >
                    <Plus size={16} />
                    New case
                  </button>
                </>
              ) : (
                <button
                  className="subtle"
                  disabled={loading}
                  onClick={() => {
                    E("");
                    void refresh();
                  }}
                >
                  <RefreshCw size={14} />
                  Refresh
                </button>
              )}
            </div>
          </div>
          {!modal && errorBox}
          {!data ? (
            <div className="empty panel">
              {loading ? (
                <>
                  <LoaderCircle className="spin" />
                  Loading workspace…
                </>
              ) : (
                <button className="subtle" onClick={() => void refresh()}>
                  Retry loading workspace
                </button>
              )}
            </div>
          ) : (
            <>
              {page === "Overview" && (
                <>
                  <Banner
                    brief={data.brief}
                    onOpen={() => navigate("Shift briefing")}
                  />
                  <SnapshotQueue cases={data.cases} open={open} demo={user.role === "demo"} />
                </>
              )}
              {page === "Case explorer" && (
                <CaseQueue cases={data.cases} open={open} demo={user.role === "demo"} />
              )}
              {page === "Shift briefing" && (
                <Briefing
                  brief={data.brief}
                  cases={data.cases}
                  open={open}
                  busy={busy}
                  start={() =>
                    void run(() => api("/shift", "POST"), "Shift started")
                  }
                />
              )}
              {page === "Analytics" && (
                <Analytics cases={data.cases} report={data.report} />
              )}
              {page === "Notifications" && (
                <Notifications
                  items={data.notices}
                  open={open}
                  run={run}
                  busy={busy}
                />
              )}
              {page === "Settings" && (
                <Settings
                  key={`${data.prefs.threshold_hours}-${data.prefs.reminders}`}
                  user={user}
                  prefs={data.prefs}
                  sources={data.sources}
                  run={run}
                  busy={busy}
                  showImport={() => M("import")}
                />
              )}
            </>
          )}
          <footer>
            <span>
              <span className="pulse" /> CueAI operations console
            </span>
            <span>{stamp(new Date().toISOString())}</span>
          </footer>
        </main>
      </div>
      {modal && (
        <Modal
          wide={modal === "case" || modal === "import"}
          title={
            modal === "new"
              ? "Create manual case"
              : modal === "case"
                ? "Case workspace"
                : "Import records"
          }
          onClose={close}
        >
          {errorBox}
          {note && (
            <div role="status" className="success">
              <CheckCircle2 size={16} />
              {note}
            </div>
          )}
          {modal === "new" ? (
            <NewCase run={run} busy={busy} close={() => M(null)} />
          ) : modal === "import" ? (
            <ImportForm
              allowed={!!data?.sources.import_enabled && user.role !== "demo"}
              run={run}
              busy={busy}
            />
          ) : detail ? (
            <CaseDetail
              key={detail.id}
              c={detail}
              user={user}
              run={run}
              busy={busy}
            />
          ) : error ? (
            <Empty
              title="Unable to load case"
              text="Close the dialog and try again."
            />
          ) : (
            <div className="empty">
              <LoaderCircle className="spin" />
              Loading case…
            </div>
          )}
        </Modal>
      )}
      {note && !modal && (
        <div className="toast" role="status">
          <CheckCircle2 size={16} />
          {note}
        </div>
      )}
    </div>
  );
}
