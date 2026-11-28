import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("@/lib/forge-api", () => ({
  forgeApi: {
    getDiff: vi.fn().mockResolvedValue({ diff: "+ Added OpenTelemetry\n- Old line" }),
  },
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

import { GitHistoryDrawer } from "./GitHistoryDrawer";

describe("GitHistoryDrawer", () => {
  it("renders revisions in an accessible Drawer and triggers rollback", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const onRollback = vi.fn().mockResolvedValue(undefined);

    render(
      <GitHistoryDrawer
        runId="run_ultra_long_id_01"
        open
        onClose={onClose}
        onRollback={onRollback}
        revisions={[
          { hash: "def567890123", message: "Pass 2: refine telemetry", timestamp: "2026-11-28T02:15:00Z" },
          { hash: "abc123456789", message: "Pass 1: initial draft", timestamp: "2026-11-28T02:12:00Z" },
        ]}
      />
    );

    expect(screen.getByRole("dialog", { name: /Git revision history \(2\)/i })).toBeInTheDocument();
    expect(screen.getByText("HEAD")).toBeInTheDocument();
    expect(screen.getByText("Pass 1: initial draft")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Restore/i }));
    expect(onRollback).toHaveBeenCalledWith("abc123456789");

    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
