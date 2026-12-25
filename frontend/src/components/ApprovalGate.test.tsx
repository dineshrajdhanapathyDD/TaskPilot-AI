import { describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Execution } from "../api/types";
import { renderWithI18n } from "../test/render";
import type { Translate } from "../i18n";
import { ApprovalGate, describeArgs } from "./ApprovalGate";

const BATCH_ID = "b".repeat(32);

function execution(overrides: Partial<Execution> = {}): Execution {
  return {
    execution_id: "e1",
    task_id: "t1",
    tool: "create_calendar_event",
    status: "Awaiting Approval",
    args: { title: "Sales deck review", start: "2030-01-15T10:00:00Z", duration_minutes: 45 },
    output: null,
    error: null,
    retries: 0,
    batch_id: BATCH_ID,
    ...overrides,
  };
}

describe("ApprovalGate", () => {
  it("shows the action, its details in plain language, and the expected result", () => {
    renderWithI18n(
      <ApprovalGate batchId={BATCH_ID} executions={[execution()]} onApprove={vi.fn()} onReject={vi.fn()} />,
    );

    expect(screen.getByRole("heading", { name: "Approval needed" })).toBeInTheDocument();
    expect(screen.getByText("Create calendar event")).toBeInTheDocument();
    expect(screen.getByText("Sales deck review")).toBeInTheDocument();
    expect(screen.getByText("Length (minutes)")).toBeInTheDocument();
    expect(screen.getByText("45")).toBeInTheDocument();
    expect(screen.getByText(/A calendar file \(\.ics\)/)).toBeInTheDocument();
  });

  it("approves and rejects the whole batch by its ID", async () => {
    const user = userEvent.setup();
    const onApprove = vi.fn();
    const onReject = vi.fn();
    renderWithI18n(
      <ApprovalGate batchId={BATCH_ID} executions={[execution()]} onApprove={onApprove} onReject={onReject} />,
    );

    await user.click(screen.getByRole("button", { name: "Approve" }));
    expect(onApprove).toHaveBeenCalledWith(BATCH_ID);
    expect(onReject).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Reject" }));
    expect(onReject).toHaveBeenCalledWith(BATCH_ID);
  });

  it("lists every action in the batch", () => {
    const second = execution({ execution_id: "e2", tool: "draft_message", args: { recipient_label: "Team" } });
    renderWithI18n(
      <ApprovalGate batchId={BATCH_ID} executions={[execution(), second]} onApprove={vi.fn()} onReject={vi.fn()} />,
    );
    expect(screen.getByText("Batch of 2 actions")).toBeInTheDocument();
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(within(items[1]).getByText("Draft a message")).toBeInTheDocument();
  });

  it("disables both buttons while the batch is being decided", () => {
    renderWithI18n(
      <ApprovalGate batchId={BATCH_ID} executions={[execution()]} busy onApprove={vi.fn()} onReject={vi.fn()} />,
    );
    expect(screen.getByRole("button", { name: "Working..." })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Reject" })).toBeDisabled();
  });
});

describe("describeArgs", () => {
  // A stand-in translator that returns the key, so the labels are easy to read.
  const keyOnly: Translate = (key) => key;

  it("turns a list into a count and keeps unknown names as they are", () => {
    const lines = describeArgs({ task_ids: ["a", "b", "c"], custom_field: "x" }, keyOnly);
    expect(lines).toEqual([
      { label: "arg.task_ids", value: "approval.count" },
      { label: "custom_field", value: "x" },
    ]);
  });

  it("returns nothing when there are no arguments", () => {
    expect(describeArgs(null, keyOnly)).toEqual([]);
  });
});
