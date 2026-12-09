import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./App";
import { ChangeTimeline } from "./components/ChangeTimeline";
import { DiffViewer } from "./components/DiffViewer";
import { FitScoreBar } from "./components/FitScoreBar";
import { StatusBadge } from "./components/StatusBadge";

describe("JobPilot UI components", () => {
  it("renders FitScoreBar with accessible label", () => {
    render(<FitScoreBar score={86} />);
    expect(screen.getByLabelText("Fit score 86 out of 100")).toBeInTheDocument();
    expect(screen.getByText("86")).toBeInTheDocument();
  });

  it("renders StatusBadge", () => {
    render(<StatusBadge value="DRAFTED" />);
    expect(screen.getByText("DRAFTED")).toBeInTheDocument();
  });

  it("renders DiffViewer highlighting changed lines", () => {
    render(<DiffViewer baseText={"Line A\nLine B"} tailoredText={"Line A\nLine C"} />);
    expect(screen.getByText("Base Resume")).toBeInTheDocument();
    expect(screen.getByText(/\+ Line C/)).toBeInTheDocument();
  });

  it("renders ChangeTimeline entries", () => {
    render(
      <ChangeTimeline
        items={[
          {
            id: 1,
            entity_table: "applications",
            entity_id: 1,
            field: "status",
            old_value: "DRAFTED",
            new_value: "APPLIED",
            changed_by: "CANDIDATE",
            reason: "Approved",
            changed_at: "2026-12-09T10:00:00+00:00",
          },
        ]}
      />
    );
    expect(screen.getByText(/Approved/)).toBeInTheDocument();
  });

  it("renders navigation sidebar and Download Excel button", () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          kpis: { found: 2, shortlisted: 1, drafts: 1, sent: 0, replies: 0 },
          funnel: [],
          score_distribution: [],
          top_jobs: [],
          urgent_replies: [],
          latest_run: null,
        }),
      })
    );
    render(<App />);
    expect(screen.getByText("JobPilot")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Download Excel/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Approval Queue/i })).toBeInTheDocument();
  });
});
