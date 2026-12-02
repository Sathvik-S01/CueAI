export type User = { username: string; role: string; group_name: string };
export type Case = {
  id: number;
  number: string;
  title: string;
  product: string;
  priority: string;
  engineer: string;
  group_name: string;
  owner: string;
  status: "Active" | "Resolved";
  sla_at: string | null;
  source: string;
  servicenow_url: string | null;
  age_seconds: number;
  cumulative_seconds: number | Record<string, number>;
  business_seconds: number;
  overdue: boolean;
  classification: string;
  recommended_action: string;
  last_update: string;
  summary: string;
};
export type CaseEvent = {
  id: number;
  team: string;
  text: string;
  analysis: unknown;
  at: string;
  source: string;
};
export type Detail = Case & {
  events: CaseEvent[];
  transitions: Record<string, unknown>[];
  segments: Record<string, unknown>[];
  notifications: Notice[];
};
export type Notice = {
  id: number;
  case_id: number;
  message: string;
  severity: string;
  created_at: string;
  is_read: boolean;
};
export type Brief = {
  username: string;
  active: number;
  action_required: number;
  waiting: number;
  previous_shift: unknown;
  cases: Case[];
  new_actionable: number[];
  overdue: number[];
  sla: number[];
};
export type Sources = {
  scraper_enabled: boolean;
  session_active: boolean;
  manual_intervention: boolean;
  import_enabled: boolean;
  last_success: string | null;
  cases_retrieved: number;
  new_updates: number;
  error: string | null;
};
export type Preferences = { threshold_hours: number; reminders: boolean };
export type Preview = {
  batch_id: string | number;
  records: (Pick<Case, "title" | "product" | "priority" | "owner"> &
    Partial<Pick<Case, "number" | "classification" | "servicenow_url">> & {
      team?: string;
      timestamp?: string | null;
    })[];
  duplicate: boolean;
  approved?: boolean;
};
export type Report = {
  trend: { day: string; updates: number; new_overdue_segments: number }[];
  handoffs: Record<string, number>;
  average_age_seconds: number;
  median_age_seconds: number;
  cumulative_actionable_seconds: number;
  average_followup_delay_seconds: number;
  measured_field_accuracy: number | null;
};
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const form = body instanceof FormData;
  const res = await fetch(`/api${path}`, {
    method,
    credentials: "same-origin",
    headers:
      body !== undefined && !form
        ? { "Content-Type": "application/json" }
        : undefined,
    body: body === undefined ? undefined : form ? body : JSON.stringify(body),
  });
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const raw = data?.detail ?? data?.error;
    throw new ApiError(
      res.status,
      typeof raw === "string"
        ? raw
        : Array.isArray(raw)
          ? raw.map((v) => v.msg).join("; ")
          : `Request failed (${res.status})`,
    );
  }
  return data as T;
}
export const time = (s: number) => {
  const h = Math.floor(Math.max(0, s || 0) / 3600);
  return h >= 24
    ? `${Math.floor(h / 24)}d ${h % 24}h`
    : h
      ? `${h}h ${Math.floor((s % 3600) / 60)}m`
      : `${Math.floor(Math.max(0, s || 0) / 60)}m`;
};
export const stamp = (s: unknown) =>
  typeof s === "string" && Number.isFinite(Date.parse(s))
    ? new Date(s).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
export const format = (s: unknown): string =>
  s == null
    ? "—"
    : typeof s === "object"
      ? Object.entries(s as Record<string, unknown>)
          .map(([k, v]) => `${label(k)}: ${format(v)}`)
          .join(" · ")
      : String(s);
export const label = (s: string) =>
  s.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
