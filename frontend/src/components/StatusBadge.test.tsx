import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import { StatusBadge } from "./StatusBadge";
import { renderWithI18n } from "../test/render";

const STATUSES: [string, string][] = [
  ["Pending", "Pending"],
  ["Planned", "Planned"],
  ["Awaiting Approval", "Awaiting Approval"],
  ["Running", "Running"],
  ["Completed", "Completed"],
  ["Failed", "Failed"],
];

describe("StatusBadge", () => {
  it.each(STATUSES)("shows the label for the %s status", (status, label) => {
    renderWithI18n(<StatusBadge status={status} />);
    expect(screen.getByText(label)).toBeInTheDocument();
  });

  it("shows an unknown status as it arrives from the server", () => {
    renderWithI18n(<StatusBadge status="Archived" />);
    expect(screen.getByText("Archived")).toBeInTheDocument();
  });

});
