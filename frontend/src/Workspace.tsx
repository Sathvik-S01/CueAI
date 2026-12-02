import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Bell,
  Check,
  ChevronRight,
  CircleAlert,
  Database,
  FileCheck2,
  FileSpreadsheet,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { api, stamp, time } from "./api";
import type {
  Case,
  Notice,
  Preferences,
  Preview,
  Report,
  Sources,
  User,
} from "./api";
import { Empty } from "./ui";
type Run = (job: () => Promise<unknown>, message: string) => Promise<boolean>;
const palette = [
  "oklch(72% .17 255)",
  "oklch(80% .14 205)",
  "oklch(82% .15 77)",
  "oklch(74% .15 290)",
  "oklch(80% .15 158)",
  "oklch(76% .16 15)",
  "oklch(83% .13 104)",
  "oklch(72% .15 333)",
  "oklch(75% .09 235)",
];
export function Analytics({
  cases,
  report,
}: {
  cases: Case[];
  report: Report;
}) {
  const counts = (key: keyof Case) =>
    Object.entries(
      cases.reduce<Record<string, number>>((acc, c) => {
        const k = String(c[key] || "Not specified");
        acc[k] = (acc[k] || 0) + 1;
        return acc;
      }, {}),
    )
      .sort((a, b) => b[1] - a[1])
      .map(([name, value]) => ({ name, value }));
  const own = counts("owner"),
    pri = counts("priority"),
    age = own.map(({ name }) => {
      const rows = cases.filter((c) => c.owner === name);
      return {
        name,
        avg: rows.reduce((n, c) => n + c.age_seconds, 0) / rows.length,
        max: Math.max(...rows.map((c) => c.age_seconds)),
        over: rows.filter((c) => c.overdue).length,
      };
    });
  return (
    <>
      <section className="panel mb-5">
        <div className="panel-head">
          <h2>Seven-day activity</h2>
          <small>Workspace · UTC</small>
        </div>
        <div className="chart-area">
          <ResponsiveContainer width="100%" height={210}>
            <BarChart data={report.trend} margin={{ left: -20, right: 15 }}>
              <CartesianGrid vertical={false} strokeDasharray="3 4" />
              <XAxis
                dataKey="day"
                tickFormatter={(v) => String(v).slice(5)}
                tick={{ fontSize: 11 }}
              />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Bar
                dataKey="updates"
                name="Case updates"
                fill={palette[0]}
                radius={[3, 3, 0, 0]}
              />
              <Bar
                dataKey="new_overdue_segments"
                name="New overdue segments"
                fill={palette[2]}
                radius={[3, 3, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
          <div className="legend">
            <span>
              <i style={{ background: palette[0] }} />
              Case updates
            </span>
            <span>
              <i style={{ background: palette[2] }} />
              New overdue segments
            </span>
          </div>
        </div>
      </section>
      <div className="charts">
        <section className="panel">
          <div className="panel-head">
            <h2>Actionable time</h2>
          </div>
          <dl className="kv inset">
            {[
              ["Average current age", time(report.average_age_seconds)],
              ["Median current age", time(report.median_age_seconds)],
              [
                "Cumulative actionable age",
                time(report.cumulative_actionable_seconds),
              ],
              [
                "Average follow-up delay",
                time(report.average_followup_delay_seconds),
              ],
              [
                "Field accuracy",
                report.measured_field_accuracy === null
                  ? "Not measured"
                  : String(report.measured_field_accuracy),
              ],
            ].map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
        </section>
        <section className="panel">
          <div className="panel-head">
            <h2>Confirmed handoffs</h2>
          </div>
          {Object.keys(report.handoffs).length ? (
            <dl className="kv inset">
              {Object.entries(report.handoffs)
                .sort((a, b) => b[1] - a[1])
                .map(([k, v]) => (
                  <div key={k}>
                    <dt>{k}</dt>
                    <dd>{v}</dd>
                  </div>
                ))}
            </dl>
          ) : (
            <Empty
              title="No handoffs yet"
              text="Confirmed ownership changes appear here."
            />
          )}
        </section>
      </div>
      <div className="scope-row">
        <span>
          <strong>{cases.length}</strong> active cases assigned to you
        </span>
      </div>
      <div className="charts">
        <section className="panel">
          <div className="panel-head">
            <h2>Cases by owner</h2>
          </div>
          {own.length ? (
            <div className="chart-area">
              <ResponsiveContainer width="100%" height={260}>
                <BarChart
                  data={own}
                  margin={{ left: -18, right: 18, bottom: 13 }}
                >
                  <CartesianGrid vertical={false} strokeDasharray="3 4" />
                  <XAxis
                    dataKey="name"
                    tick={{ fontSize: 10 }}
                    interval={0}
                    angle={-15}
                    textAnchor="end"
                  />
                  <YAxis allowDecimals={false} />
                  <Tooltip />
                  <Bar dataKey="value" name="Cases" radius={[4, 4, 0, 0]}>
                    {own.map((r, i) => (
                      <Cell key={r.name} fill={palette[i % palette.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <Empty
              title="No active cases"
              text="Active cases assigned to you appear here."
            />
          )}
        </section>
        <section className="panel">
          <div className="panel-head">
            <h2>Priority distribution</h2>
          </div>
          {pri.length ? (
            <div className="donut">
              <ResponsiveContainer width="100%" height={180}>
                <PieChart>
                  <Pie
                    data={pri}
                    dataKey="value"
                    innerRadius={45}
                    outerRadius={72}
                    paddingAngle={3}
                  >
                    {pri.map((r, i) => (
                      <Cell key={r.name} fill={palette[i % palette.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
              <div className="legend">
                {pri.map((r, i) => (
                  <span key={r.name}>
                    <i style={{ background: palette[i % palette.length] }} />
                    {r.name}: {r.value}
                  </span>
                ))}
              </div>
            </div>
          ) : (
            <Empty title="No priority data" text="No cases match this scope." />
          )}
        </section>
      </div>
      <section className="panel">
        <div className="panel-head">
          <h2>Ownership aging</h2>
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Owner",
                  "Average current age",
                  "Longest current age",
                  "Overdue",
                ].map((v) => (
                  <th key={v}>{v}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {age.map((row) => (
                <tr key={row.name}>
                  <td>{row.name}</td>
                  <td>{time(row.avg)}</td>
                  <td>{time(row.max)}</td>
                  <td>{row.over}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
export function Notifications({
  items,
  open,
  run,
  busy,
}: {
  items: Notice[];
  open: (id: number) => void;
  run: Run;
  busy: boolean;
}) {
  const [only, setOnly] = useState(false),
    visible = items.filter((n) => !only || !n.is_read);
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>
          Activity inbox <span className="count">{visible.length}</span>
        </h2>
        <label className="inline-label">
          <input
            type="checkbox"
            checked={only}
            onChange={(e) => setOnly(e.target.checked)}
          />
          Unread only
        </label>
      </div>
      {visible.length ? (
        visible.map((n) => (
          <article
            className={"notice " + (n.is_read ? "" : "unread")}
            key={n.id}
          >
            <div className="metric-icon sage">
              <Bell size={16} />
            </div>
            <div className="grow">
              <small>
                {n.severity} · {stamp(n.created_at)}
              </small>
              <p>{n.message}</p>
              <button className="text-button" onClick={() => open(n.case_id)}>
                Open case <ChevronRight size={14} />
              </button>
            </div>
            {!n.is_read && (
              <button
                className="subtle"
                disabled={busy}
                onClick={() =>
                  void run(
                    () => api(`/notifications/${n.id}/read`, "POST"),
                    "Marked as read",
                  )
                }
              >
                <Check size={14} />
                Mark read
              </button>
            )}
          </article>
        ))
      ) : (
        <Empty
          title="You're caught up"
          text="New notifications will appear here."
        />
      )}
    </section>
  );
}
export function ImportForm({
  allowed,
  run,
  busy,
}: {
  allowed: boolean;
  run: Run;
  busy: boolean;
}) {
  const [file, setFile] = useState<File | null>(null),
    [preview, setPreview] = useState<Preview | null>(null),
    [key, k] = useState(0);
  const clear = () => {
    setPreview(null);
    setFile(null);
    k((v) => v + 1);
  };
  return (
    <div className="form">
      <p>
        Review sanitized records before they enter the queue. Names and free
        text are discarded. Submit only an approved export.
      </p>
      <div className="callout">
        <FileSpreadsheet size={19} />
        <span>
          <b>CSV or XLSX columns</b>
          <br />
          <code>case_number, product, priority, owner, classification</code>
          <br />
          <small>Optional: timestamp, team. Use controlled categories.</small>
          <br />
          <small>A scoped HTML snapshot in the approved fixture format can also supply a ServiceNow record link. Do not upload a full session or arbitrary saved page.</small>
        </span>
      </div>
      {!allowed ? (
        <div className="warning">
          <ShieldCheck size={18} />
          Import is disabled for this workspace.
        </div>
      ) : !preview ? (
        <form
          className="form"
          onSubmit={async (e) => {
            e.preventDefault();
            if (!file) return;
            const data = new FormData();
            data.append("file", file);
            await run(
              async () =>
                setPreview(await api<Preview>("/import", "POST", data)),
              "Import preview ready",
            );
          }}
        >
          <label>
            Choose export
            <input
              key={key}
              type="file"
              accept=".csv,.xlsx,.html"
              required
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </label>
          <button className="primary" disabled={busy || !file}>
            <Upload size={15} />
            Review records
          </button>
        </form>
      ) : (
        <>
          <h3>Sanitized preview · {preview.records.length} records</h3>
          {preview.duplicate && (
            <div className="warning">
              {preview.approved !== false
                ? "This batch has already been processed."
                : "This batch was staged before. Review it to complete approval."}
            </div>
          )}
          <div className="table-scroll preview-table">
            <table>
              <thead>
                <tr>
                  {[
                    "Pseudonym",
                    "Title",
                    "Product",
                    "Priority",
                    "Owner",
                    "Classification",
                    "Team",
                    "Source time",
                  ].map((v) => (
                    <th key={v}>{v}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview.records.map((r, i) => (
                  <tr key={i}>
                    <td>{r.number || "—"}{r.servicenow_url && <small>Record link: {r.servicenow_url}</small>}</td>
                    <td>{r.title}</td>
                    <td>{r.product}</td>
                    <td>{r.priority}</td>
                    <td>{r.owner}</td>
                    <td>{r.classification || "—"}</td>
                    <td>{r.team || "—"}</td>
                    <td>{stamp(r.timestamp)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="actions">
            <button className="subtle" onClick={clear}>
              Discard preview
            </button>
            <button
              className="primary"
              disabled={
                busy ||
                (preview.approved ?? preview.duplicate) ||
                !preview.records.length
              }
              onClick={async () => {
                if (
                  await run(
                    () =>
                      api(
                        `/import/${encodeURIComponent(preview.batch_id)}/approve`,
                        "POST",
                      ),
                    "Approved records imported",
                  )
                )
                  clear();
              }}
            >
              <FileCheck2 size={16} />
              Approve import
            </button>
          </div>
        </>
      )}
    </div>
  );
}
export function Settings({
  user,
  prefs,
  sources,
  run,
  busy,
  showImport,
}: {
  user: User;
  prefs: Preferences;
  sources: Sources;
  run: Run;
  busy: boolean;
  showImport: () => void;
}) {
  const [hours, h] = useState(String(prefs.threshold_hours)),
    [reminders, r] = useState(prefs.reminders),
    [reset, s] = useState(false);
  return (
    <div className="settings">
      <section className="panel">
        <div className="panel-head">
          <h2>Ownership preferences</h2>
          <Bell size={18} />
        </div>
        <form
          className="form inset"
          onSubmit={(e) => {
            e.preventDefault();
            void run(
              () =>
                api("/preferences", "PUT", {
                  threshold_hours: Number(hours),
                  reminders,
                }),
              "Preferences saved",
            );
          }}
        >
          <label>
            Overdue threshold (hours)
            <input
              type="number"
              step="any"
              min="0.1"
              max="168"
              required
              value={hours}
              onChange={(e) => h(e.target.value)}
            />
          </label>
          <label className="inline-label">
            <input
              type="checkbox"
              checked={reminders}
              onChange={(e) => r(e.target.checked)}
            />
            Enable reminders
          </label>
          <button className="primary" disabled={busy}>
            Save preferences
          </button>
        </form>
      </section>
      <section className="panel">
        <div className="panel-head">
          <h2>Data sources</h2>
          <Database size={18} />
        </div>
        <div className="inset">
          <dl className="kv">
            {[
              ["Scraper", sources.scraper_enabled ? "Enabled" : "Disabled"],
              ["ServiceNow scope", "My currently assigned active cases only"],
              [
                "Authenticated session",
                sources.session_active ? "Active" : "Inactive",
              ],
              [
                "Manual intervention",
                sources.manual_intervention ? "Required" : "Not required",
              ],
              ["Import", sources.import_enabled ? "Enabled" : "Disabled"],
              [
                "Last success",
                sources.last_success
                  ? stamp(sources.last_success)
                  : "No successful sync",
              ],
              ["Cases retrieved", sources.cases_retrieved],
              ["New updates", sources.new_updates],
              ["Last error", sources.error || "None"],
            ].map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
          <button className="subtle" onClick={showImport}>
            <Upload size={15} />
            Import records
          </button>
        </div>
      </section>
      {user.role === "admin" && (
        <section className="panel">
          <div className="panel-head">
            <h2>Administrator access</h2>
            <ShieldCheck size={18} />
          </div>
          <div className="inset form">
            <p>
              Approved imports are configured locally by the workspace
              administrator. Production data cannot be reset here.
            </p>
            <button
              className="subtle"
              disabled={!sources.import_enabled}
              onClick={showImport}
            >
              <Upload size={15} />
              Review an approved export
            </button>
          </div>
        </section>
      )}
      {user.role === "demo" && (
        <section className="panel">
          <div className="panel-head">
            <h2>Workspace administration</h2>
            <ShieldCheck size={18} />
          </div>
          <div className="inset form">
            <p>Reset this private synthetic demo workspace.</p>
            {reset ? (
              <div className="warning form">
                <b>Confirm workspace reset?</b>
                <div className="actions">
                  <button className="subtle" onClick={() => s(false)}>
                    Cancel
                  </button>
                  <button
                    className="destructive"
                    disabled={busy}
                    onClick={async () => {
                      if (
                        await run(
                          () => api("/admin/reset", "POST"),
                          "Workspace reset",
                        )
                      )
                        s(false);
                    }}
                  >
                    Confirm reset
                  </button>
                </div>
              </div>
            ) : (
              <button className="subtle" onClick={() => s(true)}>
                <CircleAlert size={15} />
                Reset workspace
              </button>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
