import { useState } from "react";
import {
  Activity,
  BriefcaseBusiness,
  CircleAlert,
  ArrowDownUp,
  ChevronRight,
  Clock3,
  Filter,
  History,
  ListFilter,
  Search,
  WandSparkles,
} from "lucide-react";
import type { Case, Detail, User } from "./api";
import { api, format, label, stamp, time } from "./api";
import { CaseTable, Empty, Priority, Status } from "./ui";

export const owners = [
  "Support",
  "GTS",
  "Engineering",
  "SAP",
  "PS",
  "DBA",
  "Customer",
  "Incident Management",
  "Other",
];
const snapshots = [
  {label: "Active cases", caption: "Assigned to you", icon: BriefcaseBusiness, tone: "blue", matches: () => true},
  {label: "Action required", caption: "Your next action", icon: Activity, tone: "cyan", matches: (c: Case) => c.owner === "Support"},
  {label: "Waiting on others", caption: "Partner or customer", icon: Clock3, tone: "violet", matches: (c: Case) => c.owner !== "Support"},
  {label: "Overdue cases", caption: "Past follow-up threshold", icon: CircleAlert, tone: "amber", matches: (c: Case) => c.overdue},
] as const;

export function SnapshotQueue({cases, open, demo = false}: {cases: Case[]; open: (id: number) => void; demo?: boolean}) {
  const [selected, select] = useState<(typeof snapshots)[number]["label"] | null>(null);
  const cards = snapshots.map(card => ({...card, rows: cases.filter(c => card.matches(c))}));
  const current = cards.find(card => card.label === selected);
  return <>
    <div className="section-title"><h2>Queue snapshot</h2><span>Select a card to filter</span></div>
    <div className="metrics" role="group" aria-label="Queue filters">
      {cards.map(({label, caption, icon: Icon, tone, rows}) =>
        <button type="button" className={`metric tone-${tone}`} key={label}
          aria-pressed={selected === label} aria-controls="snapshot-results"
          onClick={() => select(selected === label ? null : label)}>
          <span className="metric-icon"><Icon size={18}/></span>
          <span className="metric-label">{label}</span><strong>{rows.length}</strong><small>{caption}</small>
        </button>)}
    </div>
    <div id="snapshot-results">
      {current && <div className="filter-strip"><span role="status">{current.label} · {current.rows.length} matching cases</span>
        <button onClick={() => select(null)}>Clear card filter</button></div>}
      <CaseQueue key={selected || "all"} cases={current?.rows ?? cases} open={open} limit={6} demo={demo}/>
    </div>
  </>;
}
export function CaseQueue({
  cases,
  open,
  demo = false,
  limit,
}: {
  cases: Case[];
  open: (id: number) => void;
  demo?: boolean;
  limit?: number;
}) {
  const [query, q] = useState(""),
    [filters, f] = useState<Record<string, string>>({}),
    [advanced, a] = useState(false),
    [sort, s] = useState("Recent update"),
    [page, p] = useState(0);
  const update = (key: string, value: string) => {
    f((prev) => ({ ...prev, [key]: value }));
    p(0);
  };
  const filtered = cases
    .filter(
      (c) =>
        `${c.number} ${c.title} ${c.product} ${c.engineer} ${c.summary}`
          .toLowerCase()
          .includes(query.toLowerCase()) &&
        Object.entries(filters).every(
          ([k, v]) =>
            !v ||
            (k === "overdue"
              ? c.overdue && c.status === "Active"
              : k === "sla"
                ? c.status === "Active" &&
                  !!c.sla_at &&
                  (v === "Breached"
                    ? Date.parse(c.sla_at) <= Date.now()
                    : Date.parse(c.sla_at) > Date.now() &&
                      Date.parse(c.sla_at) <= Date.now() + 7200000)
                : c[k as keyof Case] === v),
        ),
    )
    .sort((a, b) =>
      sort === "Oldest ownership"
        ? b.age_seconds - a.age_seconds
        : sort === "SLA due"
          ? (a.sla_at ? Date.parse(a.sla_at) : Infinity) -
            (b.sla_at ? Date.parse(b.sla_at) : Infinity)
          : Date.parse(b.last_update) - Date.parse(a.last_update),
    );
  const size = limit || 12,
    total = Math.ceil(filtered.length / size),
    current = Math.min(page, Math.max(0, total - 1));
  const select = (key: keyof Case, name: string) => (
    <label className="select-wrap" key={key}>
      <span className="sr-only">{name}</span>
      <select
        aria-label={name}
        value={filters[key] || ""}
        onChange={(e) => update(key, e.target.value)}
      >
        <option value="">{name}</option>
        {Array.from(
          new Set(cases.map((c) => String(c[key] ?? "")).filter(Boolean)),
        )
          .sort()
          .map((v) => (
            <option key={v}>{v}</option>
          ))}
      </select>
    </label>
  );
  return (
    <section className="panel queue">
      <div className="panel-head">
        <div className="flex items-center gap-2">
          <h2>My active cases</h2>
          <span className="count">{filtered.length}</span>
        </div>
        <button
          className="subtle"
          onClick={() => a(!advanced)}
          aria-expanded={advanced}
        >
          <ListFilter size={15} />
          Filters
          {Object.values(filters).filter(Boolean).length > 0
            ? " · " + Object.values(filters).filter(Boolean).length
            : ""}
        </button>
      </div>
      <div className="toolbar">
        <label className="search">
          <Search size={16} />
          <input
            aria-label="Search cases"
            placeholder="Search cases…"
            value={query}
            onChange={(e) => {
              q(e.target.value);
              p(0);
            }}
          />
        </label>
        {select("owner", "All owners")}
        {select("priority", "All priorities")}
        <label className="select-wrap">
          <ArrowDownUp size={14} />
          <select
            aria-label="Sort cases"
            value={sort}
            onChange={(e) => {
              s(e.target.value);
              p(0);
            }}
          >
            {["Recent update", "Oldest ownership", "SLA due"].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </label>
      </div>
      {advanced && (
        <div className="toolbar filters">
          <Filter size={15} />
          {select("product", "All products")}
          {select("classification", "All classifications")}
          {select("source", "All sources")}
          <label className="select-wrap">
            <select
              aria-label="SLA risk"
              value={filters.sla || ""}
              onChange={(e) => update("sla", e.target.value)}
            >
              <option value="">All SLA targets</option>
              <option>Due within 2h</option>
              <option>Breached</option>
            </select>
          </label>
          <label className="inline-label">
            <input
              type="checkbox"
              checked={!!filters.overdue}
              onChange={(e) => update("overdue", e.target.checked ? "yes" : "")}
            />
            Overdue only
          </label>
          <button
            className="text-button"
            onClick={() => {
              f({});
              q("");
              p(0);
            }}
          >
            Clear filters
          </button>
        </div>
      )}
      <CaseTable
        demo={demo}
        cases={filtered.slice(current * size, (current + 1) * size)}
        open={open}
      />
      {filtered.length > 0 && (
        <div className="pagination">
          <small>
            Showing {current * size + 1}–
            {Math.min((current + 1) * size, filtered.length)} of{" "}
            {filtered.length} cases
          </small>
          <button disabled={current === 0} onClick={() => p(current - 1)}>
            Previous
          </button>
          <button
            disabled={current + 1 >= total}
            onClick={() => p(current + 1)}
          >
            Next
          </button>
        </div>
      )}
    </section>
  );
}
type Run = (job: () => Promise<unknown>, message: string) => Promise<boolean>;
export function NewCase({
  run,
  busy,
  close,
}: {
  run: Run;
  busy: boolean;
  close: () => void;
}) {
  const [title, t] = useState(""),
    [product, p] = useState(""),
    [priority, r] = useState("P2"),
    [owner, o] = useState("Support");
  return (
    <form
      className="form"
      onSubmit={async (e) => {
        e.preventDefault();
        if (
          await run(
            () =>
              api("/cases", "POST", {
                title: title.trim(),
                product: product.trim(),
                priority,
                owner,
              }),
            "Case created",
          )
        )
          close();
      }}
    >
      <p>
        Track a new case in this workspace. Use only approved, non-sensitive
        case information.
      </p>
      <label>
        Case title
        <input
          required
          maxLength={160}
          value={title}
          onChange={(e) => t(e.target.value)}
          placeholder="Short case description"
        />
      </label>
      <label>
        Product
        <select required value={product} onChange={(e) => p(e.target.value)}>
          <option value="">Select a product</option>
          {["Content Server", "Extended ECM", "OTDS", "PowerDocs", "Other"].map(
            (v) => (
              <option key={v}>{v}</option>
            ),
          )}
        </select>
      </label>
      <div className="form-row">
        <label>
          Priority
          <select value={priority} onChange={(e) => r(e.target.value)}>
            {["P1", "P2", "P3", "P4"].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </label>
        <label>
          Current owner
          <select value={owner} onChange={(e) => o(e.target.value)}>
            {owners.map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </label>
      </div>
      <button
        disabled={busy || !title.trim() || !product.trim()}
        className="primary"
      >
        Create case
      </button>
    </form>
  );
}
export function CaseDetail({
  c,
  user,
  run,
  busy,
}: {
  c: Detail;
  user: User;
  run: Run;
  busy: boolean;
}) {
  const [tab, setTab] = useState("Timeline"),
    [text, t] = useState(""),
    [team, setTeam] = useState("Support"),
    [owner, o] = useState(c.owner),
    [reason, r] = useState(""),
    [eventId, eid] = useState(""),
    [resolve, setResolve] = useState(false);
  const ownerList = Array.from(new Set([c.owner, ...owners]));
  const canConfirm = c.status === "Active" && user.username === c.engineer;
  const canEdit =
    c.status === "Active" &&
    (canConfirm || ["admin", "demo"].includes(user.role));
  const selected = c.events.find((e) => e.id === Number(eventId));
  const feed = [
    ...c.events.map((event) => ({
      type: "update" as const,
      at: event.at,
      event,
    })),
    ...c.transitions.map((row) => ({
      type: "handoff" as const,
      at: String(row.at),
      row,
    })),
    ...(c.notifications || []).map((notice) => ({
      type: "notification" as const,
      at: notice.created_at,
      notice,
    })),
  ].sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
  const suggest = (id: number) => {
    const event = c.events.find((e) => e.id === id);
    const analysis = event?.analysis as { suggested_owner?: string } | null;
    eid(String(id));
    if (
      analysis?.suggested_owner &&
      ownerList.includes(analysis.suggested_owner)
    )
      o(analysis.suggested_owner);
    setTab("Ownership");
  };
  return (
    <>
      <div className="detail-intro">
        <div className="flex items-center gap-2">
          <span className="case-link">{c.number}</span>
          <Status value={c.status} />
          <Priority value={c.priority} />
        </div>
        <h2>{c.title}</h2>
        <p>{c.summary || "No summary available."}</p>
        <div className="detail-grid">
          {[
            ["Current owner", c.owner],
            [
              "Current actionable age",
              c.owner === "Support" && c.status === "Active"
                ? time(c.age_seconds)
                : "Paused",
            ],
            [
              "Cumulative age",
              typeof c.cumulative_seconds === "number"
                ? time(c.cumulative_seconds)
                : Object.entries(c.cumulative_seconds || {})
                    .map(([k, v]) => `${k}: ${time(v)}`)
                    .join(" · "),
            ],
            ["Business time", time(c.business_seconds)],
            ["Engineer", c.engineer],
            ["Group", c.group_name],
            ["Product", c.product],
            ["SLA target", stamp(c.sla_at)],
            ["Source", c.source],
            ["Classification", c.classification],
          ].map(([k, v]) => (
            <div key={k}>
              <small>{k}</small>
              <strong>{v || "—"}</strong>
            </div>
          ))}
        </div>
        {c.recommended_action && (
          <div className="callout">
            <WandSparkles size={16} />
            <span>
              <b>Recommended action</b>
              <br />
              {c.recommended_action}
            </span>
          </div>
        )}
      </div>
      <div className="tabs">
        {["Timeline", "Ownership", ...(canEdit ? ["Add update"] : [])].map(
          (v) => (
            <button
              key={v}
              className={tab === v ? "active" : ""}
              onClick={() => setTab(v)}
            >
              {v}
            </button>
          ),
        )}
      </div>
      {tab === "Timeline" ? (
        <div className="timeline">
          <div className="timeline-head">
            <h3>Activity timeline</h3>
            {user.role === "demo" && (
              <button
                className="subtle"
                disabled={busy || c.status === "Resolved"}
                onClick={() =>
                  void run(
                    () => api(`/cases/${c.id}/simulate`, "POST"),
                    "Update simulated",
                  )
                }
              >
                <WandSparkles size={14} />
                Simulate update
              </button>
            )}
          </div>
          {feed.length ? (
            feed.map((item) => {
              if (item.type === "handoff") {
                const row = item.row;
                return (
                  <article key={`handoff-${row.id}`}>
                    <span className="timeline-icon">
                      <History size={15} />
                    </span>
                    <div>
                      <b>Ownership decision</b>{" "}
                      <small>
                        {stamp(item.at)} · {format(row.actor)}
                      </small>
                      <p>
                        {row.from_owner ? format(row.from_owner) + " → " : ""}
                        {format(row.to_owner)} · {format(row.status)}
                      </p>
                      <small>
                        {format(row.reason)} · Effective{" "}
                        {stamp(row.effective_at)}
                      </small>
                    </div>
                  </article>
                );
              }
              if (item.type === "notification") {
                const n = item.notice;
                return (
                  <article key={`notice-${n.id}`}>
                    <span className="timeline-icon">
                      <Clock3 size={15} />
                    </span>
                    <div>
                      <b>{n.severity} notification</b>{" "}
                      <small>{stamp(n.created_at)}</small>
                      <p>{n.message}</p>
                    </div>
                  </article>
                );
              }
              const ev = item.event,
                insight = ev.analysis as {
                  classification?: string;
                  suggested_owner?: string;
                  confidence?: number;
                  needs_review?: boolean;
                } | null;
              return (
                <article key={ev.id}>
                  <span className="timeline-icon">
                    <Clock3 size={15} />
                  </span>
                  <div>
                    <b>{ev.team}</b>{" "}
                    <small>
                      {stamp(ev.at)} · {ev.source}
                    </small>
                    <p>{ev.text}</p>
                    {insight?.classification && (
                      <div className="analysis-tags">
                        <span>{insight.classification}</span>
                        <small>
                          Proposed: {insight.suggested_owner || "—"}
                          {typeof insight.confidence === "number"
                            ? ` · ${Math.round(100 * insight.confidence)}% confidence`
                            : ""}
                          {insight.needs_review
                            ? " · Manual review needed"
                            : ""}
                        </small>
                      </div>
                    )}
                    {!!ev.analysis && (
                      <details>
                        <summary>Analysis & evidence</summary>
                        <dl className="kv">
                          {(typeof ev.analysis === "object"
                            ? Object.entries(ev.analysis)
                            : [["Analysis", format(ev.analysis)]]
                          ).map(([k, v]) => (
                            <div key={k}>
                              <dt>{label(k)}</dt>
                              <dd>{format(v)}</dd>
                            </div>
                          ))}
                        </dl>
                      </details>
                    )}
                    {canConfirm && (
                      <button
                        className="text-button"
                        disabled={busy}
                        onClick={() => suggest(ev.id)}
                      >
                        Review ownership <ChevronRight size={13} />
                      </button>
                    )}
                  </div>
                </article>
              );
            })
          ) : (
            <Empty
              title="No events yet"
              text="Add a team update to begin the timeline."
            />
          )}
        </div>
      ) : tab === "Add update" ? (
        <form
          className="form inset"
          onSubmit={async (ev) => {
            ev.preventDefault();
            if (
              await run(
                () =>
                  api(`/cases/${c.id}/events`, "POST", {
                    team,
                    text: text.trim(),
                  }),
                "Case update added",
              )
            ) {
              t("");
              setTab("Timeline");
            }
          }}
        >
          <label>
            Source team
            <select value={team} onChange={(e) => setTeam(e.target.value)}>
              {owners.map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <label>
            Update
            <textarea
              required
              maxLength={4000}
              value={text}
              onChange={(e) => t(e.target.value)}
              placeholder="Describe the latest development"
            />
          </label>
          <button
            className="primary"
            disabled={busy || !text.trim() || c.status === "Resolved"}
          >
            Add event
          </button>
        </form>
      ) : (
        <div className="inset">
          {!canConfirm && (
            <p className="muted">
              {c.status === "Resolved"
                ? "Resolved cases are read-only."
                : `Only the assigned engineer (${c.engineer}) can confirm ownership.`}
            </p>
          )}
          {canConfirm && (
            <form
              className="form"
              onSubmit={async (e) => {
                e.preventDefault();
                if (
                  await run(
                    () =>
                      api(`/cases/${c.id}/confirm`, "POST", {
                        owner,
                        reason: reason.trim(),
                        ...(eventId ? { event_id: Number(eventId) } : {}),
                        resolve,
                      }),
                    "Ownership decision recorded",
                  )
                ) {
                  r("");
                  setResolve(false);
                  eid("");
                }
              }}
            >
              <h3>Confirm or correct ownership</h3>
              <p>
                Recommendations do not change ownership until confirmed. A
                reason is recorded for each decision.
              </p>
              <label>
                Related event
                <select
                  value={eventId}
                  onChange={(e) => {
                    if (e.target.value) suggest(Number(e.target.value));
                    else eid("");
                  }}
                >
                  <option value="">Manual correction</option>
                  {c.events.map((e) => (
                    <option value={e.id} key={e.id}>
                      {e.team} · {stamp(e.at)} · {e.text.slice(0, 55)}
                    </option>
                  ))}
                </select>
              </label>
              {selected && <p>{selected.text}</p>}
              <label>
                Confirmed owner
                <select value={owner} onChange={(e) => o(e.target.value)}>
                  {ownerList.map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </label>
              <label>
                Decision reason
                <textarea
                  required
                  maxLength={160}
                  value={reason}
                  onChange={(e) => r(e.target.value)}
                  placeholder="Explain why this team owns the next action"
                />
              </label>
              <label className="inline-label">
                <input
                  type="checkbox"
                  checked={resolve}
                  onChange={(e) => setResolve(e.target.checked)}
                />
                Mark case resolved
              </label>
              <button className="primary" disabled={busy || !reason.trim()}>
                {resolve ? "Confirm resolution" : "Confirm ownership"}
              </button>
            </form>
          )}
          {[
            ["Ownership transitions", c.transitions],
            ["Timer segments", c.segments],
          ].map(([name, arr]) => (
            <details key={String(name)} className="history">
              <summary>
                <History size={15} />
                {String(name)} ({(arr as unknown[]).length})
              </summary>
              {(arr as Record<string, unknown>[]).map((row, i) => (
                <dl className="kv" key={i}>
                  {Object.entries(row)
                    .filter(([k]) => !["case_id", "id"].includes(k))
                    .map(([k, v]) => (
                      <div key={k}>
                        <dt>{label(k)}</dt>
                        <dd>
                          {k.endsWith("_at") || k === "at"
                            ? stamp(v)
                            : format(v)}
                        </dd>
                      </div>
                    ))}
                </dl>
              ))}
            </details>
          ))}
        </div>
      )}
    </>
  );
}
