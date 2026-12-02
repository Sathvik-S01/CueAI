import { useEffect, useId, useRef } from "react";
import type { ReactNode } from "react";
import {
  ArrowRight,
  Bell,
  CheckCircle2,
  ChevronRight,
  ExternalLink,
  Layers3,
  X,
} from "lucide-react";
import type { Brief, Case } from "./api";
import { stamp, time } from "./api";
export function Brand() {
  return (
    <span className="brand">
      <svg viewBox="0 0 42 42" width="36" height="36" aria-hidden="true">
        <rect width="42" height="42" rx="11" fill="var(--blue)" />
        <path d="M9 29 18 12h6l-9 17zm11 0 9-17h5l-9 17z" fill="white" />
      </svg>
      Cue<span className="brand-dot">AI</span>
    </span>
  );
}
export function Contours() {
  return (
    <svg
      className="contours"
      viewBox="0 0 600 270"
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
    >
      {Array.from({ length: 25 }, (_, i) => (
        <path
          key={i}
          d={`M${-95 + i * 2} ${60 + i * 6} C ${65 + i * 3} ${205 + i * 6}, ${168 + i * 2} ${-105 + i * 3}, ${290 + i * 4} ${28 + i * 5} S ${445 + i * 3} ${280 + i * 5}, ${665 + i * 2} ${8 + i * 4}`}
          fill="none"
          stroke="currentColor"
          strokeWidth="1.15"
        />
      ))}
    </svg>
  );
}
export function AmbientArt() {
  return (
    <>
      <div className="ambient-field" aria-hidden="true" />
      <Contours />
    </>
  );
}
export function Empty({
  title = "No matching cases",
  text = "Try adjusting your search or filters.",
}: {
  title?: string;
  text?: string;
}) {
  return (
    <div className="empty">
      <Layers3 size={23} />
      <strong>{title}</strong>
      <span>{text}</span>
    </div>
  );
}
export function Modal({
  title,
  children,
  onClose,
  wide = false,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null),
    id = useId();
  useEffect(() => {
    const d = ref.current,
      prev = document.activeElement as HTMLElement;
    d?.showModal();
    return () => {
      d?.close();
      prev?.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className={wide ? "wide" : ""}
    >
      <div className="modal-head">
        <h2 id={id}>{title}</h2>
        <button
          className="icon-btn"
          aria-label="Close dialog"
          onClick={onClose}
        >
          <X size={18} />
        </button>
      </div>
      <div className="modal-body">{children}</div>
    </dialog>
  );
}
export function Status({ value }: { value: string }) {
  return (
    <span className={"chip " + (value === "Resolved" ? "neutral" : "green")}>
      <i />
      {value}
    </span>
  );
}
export function Priority({ value }: { value: string }) {
  return (
    <span
      className={
        "priority " + (/critical|high|p[01]|sev[01]/i.test(value) ? "hot" : "")
      }
    >
      <i />
      <i />
      <i />
      {value}
    </span>
  );
}
export function Banner({
  brief,
  onOpen,
}: {
  brief: Brief;
  onOpen: () => void;
}) {
  return (
    <section
      className="banner"
      onPointerMove={(e) => {
        if (e.pointerType !== "mouse" ||
            !window.matchMedia("(prefers-reduced-motion: no-preference) and (hover: hover)").matches) return;
        const bounds = e.currentTarget.getBoundingClientRect();
        e.currentTarget.style.setProperty("--glow-x", `${e.clientX - bounds.left}px`);
        e.currentTarget.style.setProperty("--glow-y", `${e.clientY - bounds.top}px`);
      }}
    >
      <AmbientArt />
      <div className="relative z-10">
        <div className="kicker light">
          <span className="pulse" /> SHIFT INTELLIGENCE
        </div>
        <h2>Your shift, at a glance.</h2>
        <p>
          {brief.action_required}{" "}
          {brief.action_required === 1 ? "case needs" : "cases need"} your
          attention. {brief.waiting} waiting on another owner.
        </p>
        <button className="banner-link" onClick={onOpen}>
          Open shift briefing <ArrowRight size={14} />
        </button>
      </div>
    </section>
  );
}
export function CaseTable({
  cases,
  open,
  demo = false,
}: {
  cases: Case[];
  open: (id: number) => void;
  demo?: boolean;
}) {
  return cases.length ? (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            {[
              "Case",
              "Priority",
              "Current owner",
              "Actionable age",
              "Status",
              "",
            ].map((h, i) => (
              <th key={i}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {cases.map((c) => (
            <tr key={c.id}>
              <td>
                <button className="case-link" onClick={() => open(c.id)}>
                  {c.number}
                </button>
                <div className="case-title">{c.title}</div>
                <small>{c.product}</small>
                {(demo || c.servicenow_url) && (
                  <a className="visit-case" href={demo ? `/?demoCase=${c.id}` : c.servicenow_url ?? undefined} target="_blank" rel="noopener noreferrer"
                    aria-label={`Visit ${c.number} in ServiceNow${demo ? " demo preview" : ""} (opens in a new tab)`}>
                    Visit case in ServiceNow <ExternalLink size={12} aria-hidden="true" />
                    {demo && <span className="chip neutral">Demo</span>}
                  </a>
                )}
              </td>
              <td>
                <Priority value={c.priority} />
              </td>
              <td>
                <span className="owner-dot" />
                {c.owner}
                <small>{c.engineer}</small>
              </td>
              <td className={c.overdue ? "danger" : ""}>
                {c.status === "Resolved"
                  ? "Stopped"
                  : c.owner === "Support"
                    ? time(c.age_seconds)
                    : "Paused"}
                {c.overdue && <small>Overdue</small>}
              </td>
              <td>
                <Status value={c.status} />
              </td>
              <td>
                <button
                  aria-label={`Open ${c.number}`}
                  className="icon-btn"
                  onClick={() => open(c.id)}
                >
                  <ChevronRight size={16} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : (
    <Empty />
  );
}
export function Briefing({
  brief,
  cases,
  open,
  start,
  busy,
}: {
  brief: Brief;
  cases: Case[];
  open: (id: number) => void;
  start: () => void;
  busy: boolean;
}) {
  const groups = [
    ["Newly actionable", brief.new_actionable],
    ["Overdue ownership", brief.overdue],
    ["SLA attention", brief.sla],
  ] as const;
  return (
    <>
      <section className="panel briefing-intro">
        <div className="kicker">
          <Bell size={13} /> PERSONAL HANDOFF
        </div>
        <h2>{brief.username}’s shift briefing</h2>
        <p>
          {brief.active} active · {brief.action_required} requiring action ·{" "}
          {brief.waiting} waiting
        </p>
        <p className="muted">Previous shift: {stamp(brief.previous_shift)}</p>
        <button className="primary" disabled={busy} onClick={start}>
          <CheckCircle2 size={16} />
          Start my shift
        </button>
      </section>
      <div className="brief-grid">
        {groups.map(([name, ids]) => (
          <section className="panel" key={name}>
            <div className="panel-head">
              <h3>{name}</h3>
              <span className="count">{ids.length}</span>
            </div>
            {ids.length ? (
              ids.map((id) => {
                const c = cases.find((x) => x.id === id);
                return (
                  <button
                    key={id}
                    className="queue-item"
                    onClick={() => open(id)}
                  >
                    <span>
                      <b>{c?.number || `Case ${id}`}</b>
                      <small>{c?.title}</small>
                    </span>
                    <ChevronRight size={15} />
                  </button>
                );
              })
            ) : (
              <Empty title="All clear" text="No cases in this group." />
            )}
          </section>
        ))}
      </div>
      <section className="panel mt-4">
        <div className="panel-head">
          <h2>My active cases</h2>
        </div>
        {brief.cases.length ? (
          brief.cases.map((c) => (
            <button
              key={c.id}
              className="queue-item"
              onClick={() => open(c.id)}
            >
              <span>
                <b>
                  {c.number} · {c.title}
                </b>
                <small>
                  {c.owner} · {c.classification} · {c.summary}
                </small>
                <small>Next: {c.recommended_action}</small>
              </span>
              <ChevronRight size={15} />
            </button>
          ))
        ) : (
          <Empty
            title="No active assignments"
            text="Your active cases will appear here."
          />
        )}
      </section>
    </>
  );
}
