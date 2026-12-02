import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CaseQueue, CaseDetail, SnapshotQueue } from "./CaseViews";
import { ImportForm } from "./Workspace";
import type { Case, Detail, User } from "./api";
const user: User = {
  username: "alex",
  role: "engineer",
  group_name: "Cloud Support",
};
const base: Case = {
  id: 1,
  number: "T-01",
  title: "Index queue delayed",
  priority: "P1",
  product: "Content Server",
  engineer: "alex",
  owner: "Support",
  source: "manual",
  servicenow_url: null,
  group_name: "Cloud Support",
  status: "Active",
  sla_at: null,
  age_seconds: 18000,
  cumulative_seconds: 25000,
  business_seconds: 8000,
  overdue: true,
  summary: "Queue backlog",
  recommended_action: "Review index",
  classification: "ACTION REQUESTED",
  last_update: "2026-01-15T10:00:00Z",
};
const other: Case = {
  ...base,
  id: 2,
  number: "T-02",
  title: "Search timeout",
  owner: "GTS",
  priority: "P2",
  overdue: false,
};
const detail: Detail = {
  ...base,
  events: [
    {
      id: 7,
      team: "Support",
      text: "Please investigate with GTS.",
      at: base.last_update,
      source: "manual",
      analysis: { suggested_owner: "GTS", classification: "ACTION REQUESTED" },
    },
  ],
  transitions: [],
  segments: [],
  notifications: [],
};
const run = async (job: () => Promise<unknown>) => {
  await job();
  return true;
};
const result = (data: unknown) =>
  new Response(JSON.stringify(data), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
describe("case operations", () => {
  it("opens only a local record preview from demo rows", () => {
    render(<SnapshotQueue cases={[base, other]} open={vi.fn()} demo />);
    for (const c of [base, other]) {
      const link = screen.getByRole("link",{name:new RegExp(`${c.number} in ServiceNow demo preview`)});
      expect(link).toHaveAttribute("href",`/?demoCase=${c.id}`);
      expect(link).toHaveAttribute("target","_blank");
    }
  });
  it("offers a separate new-tab action only for a case with a captured ServiceNow link", () => {
    const url = "https://fixture.example/sn_customerservice_case.do?sys_id=00000000000000000000000000000023";
    const open = vi.fn();
    render(<SnapshotQueue cases={[{...base,servicenow_url:url},other]} open={open} />);
    const link = screen.getByRole("link",{name:/visit T-01 in ServiceNow/i});
    expect(link).toHaveAttribute("href",url);
    expect(link).toHaveAttribute("target","_blank");
    expect(link).toHaveAttribute("rel","noopener noreferrer");
    expect(screen.queryByRole("link",{name:/T-02/})).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button",{name:base.number}));
    expect(open).toHaveBeenCalledWith(base.id);
  });
  it("filters the personal queue by owner and search without offering a wider scope", () => {
    const open = vi.fn();
    render(<CaseQueue cases={[base, other]} open={open} />);
    expect(screen.queryByLabelText("Queue scope")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("All owners"), {
      target: { value: "GTS" },
    });
    expect(screen.queryByText(base.title)).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Search cases"), {
      target: { value: "timeout" },
    });
    fireEvent.click(screen.getByRole("button", { name: other.number }));
    expect(open).toHaveBeenCalledWith(other.id);
  });
  it("filters the queue to exactly the cases counted by each card and clears the selection", () => {
    const additional = {...base, id: 3, number: "T-03", overdue: false};
    render(<SnapshotQueue cases={[base, other, additional]} open={vi.fn()} />);
    const numbers = () => screen.getAllByRole("button", {name: /^T-/}).map(b => b.textContent);
    for (const [label, expected] of [
      ["Active cases", ["T-01","T-02","T-03"]],
      ["Action required", ["T-01","T-03"]],
      ["Waiting on others", ["T-02"]],
      ["Overdue cases", ["T-01"]],
    ] as const) {
      const card = screen.getByRole("button", {name: new RegExp(label)});
      fireEvent.click(card);
      expect(card).toHaveAttribute("aria-pressed","true");
      expect(card.querySelector("strong")).toHaveTextContent(String(expected.length));
      expect(numbers()).toEqual(expected);
    }
    fireEvent.click(screen.getByRole("button", {name: "Clear card filter"}));
    expect(numbers()).toEqual(["T-01","T-02","T-03"]);
  });
  it("sends an event-based ownership proposal only after explicit reason and confirmation", async () => {
    const fetch = vi.fn().mockResolvedValue(result({}));
    vi.stubGlobal("fetch", fetch);
    render(<CaseDetail c={detail} user={user} run={run} busy={false} />);
    fireEvent.click(screen.getByRole("button", { name: /review ownership/i }));
    expect(screen.getByLabelText("Confirmed owner")).toHaveValue("GTS");
    expect(
      screen.getByRole("button", { name: "Confirm ownership" }),
    ).toBeDisabled();
    expect(fetch).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Confirmed owner"), {
      target: { value: "Customer" },
    });
    fireEvent.change(screen.getByLabelText("Decision reason"), {
      target: { value: "Customer validation requested" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm ownership" }));
    await waitFor(() =>
      expect(fetch).toHaveBeenCalledWith(
        "/api/cases/1/confirm",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            owner: "Customer",
            reason: "Customer validation requested",
            event_id: 7,
            resolve: false,
          }),
        }),
      ),
    );
  });
  it("keeps confirmations read-only for a different assigned engineer", () => {
    render(
      <CaseDetail
        c={{ ...detail, engineer: "river" }}
        user={user}
        run={run}
        busy={false}
      />,
    );
    expect(
      screen.queryByRole("button", { name: /simulate update/i }),
    ).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Ownership" }));
    expect(screen.getByText(/Only the assigned engineer/)).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Confirm ownership" }),
    ).not.toBeInTheDocument();
  });
  it("requires review and allows approval of an existing unapproved import batch", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(
        result({
          batch_id: 12,
          records: [
            {
              title: "Sanitized case",
              product: "Other",
              priority: "P3",
              owner: "Support",
            },
          ],
          duplicate: true,
          approved: false,
        }),
      )
      .mockResolvedValueOnce(result({ new_updates: 1 }));
    vi.stubGlobal("fetch", fetch);
    render(<ImportForm allowed busy={false} run={run} />);
    fireEvent.change(screen.getByLabelText("Choose export"), {
      target: { files: [new File(["test"], "test.csv", { type: "text/csv" })] },
    });
    fireEvent.submit(screen.getByLabelText("Choose export").closest("form")!);
    expect(await screen.findByText("Sanitized case")).toBeVisible();
    expect(fetch).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Approve import" }));
    await waitFor(() =>
      expect(fetch).toHaveBeenCalledWith(
        "/api/import/12/approve",
        expect.objectContaining({ method: "POST" }),
      ),
    );
    await screen.findByLabelText("Choose export");
  });
  it("does not expose a file picker when import is disabled", () => {
    render(<ImportForm allowed={false} busy={false} run={run} />);
    expect(
      screen.getByText("Import is disabled for this workspace."),
    ).toBeVisible();
    expect(screen.queryByLabelText("Choose export")).not.toBeInTheDocument();
  });
});
