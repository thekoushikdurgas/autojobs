import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import {
  ConfirmDialog,
  Dialog,
  Drawer,
  ErrorDetailButton,
  SegmentedTabs,
} from "./overlays";
import { ScoreBar } from "./ScoreBar";
import { ScoreBadge } from "./ScoreBadge";
import { LONG_ERROR_MESSAGE } from "@/lib/test-fixtures/worst-case";

describe("UI overlay & feedback primitives", () => {
  it("Dialog opens, exposes dialog semantics, and closes on Escape", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(
      <Dialog open onClose={onClose} title="Inspect details" description="Full context">
        <p>Body text</p>
      </Dialog>
    );

    const dialog = screen.getByRole("dialog", { name: "Inspect details" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(screen.getByText("Body text")).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("ConfirmDialog calls onConfirm and onClose appropriately", async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn();
    const onClose = vi.fn();

    render(
      <ConfirmDialog
        open
        title="Delete run?"
        description="This permanently removes the tailoring run."
        confirmLabel="Delete run"
        tone="danger"
        onConfirm={onConfirm}
        onClose={onClose}
      />
    );

    expect(screen.getByRole("dialog", { name: "Delete run?" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Delete run" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("Drawer renders content when open and closes on Escape", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(
      <Drawer open onClose={onClose} title="Add company" description="Track a career page">
        <input aria-label="Company name" />
      </Drawer>
    );

    expect(screen.getByRole("dialog", { name: "Add company" })).toBeInTheDocument();
    expect(screen.getByLabelText("Company name")).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("SegmentedTabs supports ARIA tablist semantics and arrow-key navigation", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <SegmentedTabs
        ariaLabel="Status filter"
        value="all"
        onChange={onChange}
        options={[
          { value: "all", label: "All (12)" },
          { value: "active", label: "Active (8)" },
          { value: "failing", label: "Failing (4)" },
        ]}
      />
    );

    expect(screen.getByRole("tablist", { name: "Status filter" })).toBeInTheDocument();
    const allTab = screen.getByRole("tab", { name: /All/i });
    const activeTab = screen.getByRole("tab", { name: /Active/i });
    expect(allTab).toHaveAttribute("aria-selected", "true");
    expect(activeTab).toHaveAttribute("aria-selected", "false");

    allTab.focus();
    await user.keyboard("{ArrowRight}");
    expect(onChange).toHaveBeenCalledWith("active");
  });

  it("ErrorDetailButton opens a full-message dialog for long error strings", async () => {
    const user = userEvent.setup();
    render(<ErrorDetailButton error={LONG_ERROR_MESSAGE} title="Greenhouse error" />);

    const trigger = screen.getByRole("button", { name: /HTTP 502 Bad Gateway/i });
    await user.click(trigger);

    const dialog = screen.getByRole("dialog", { name: "Greenhouse error" });
    expect(dialog).toBeInTheDocument();
    expect(dialog).toHaveTextContent("HTTP 502 Bad Gateway");
  });

  it("ScoreBar renders GPU-composited scaleX progressbar clamped to [0, 100]", () => {
    render(<ScoreBar label="Skills" value={115} />);
    const bar = screen.getByRole("progressbar", { name: "Skills" });
    expect(bar).toHaveAttribute("aria-valuenow", "100");
    const fill = bar.firstElementChild as HTMLElement;
    expect(fill.style.transform).toBe("scaleX(1)");
  });

  it("ScoreBadge handles null and numeric scores cleanly", () => {
    const { rerender } = render(<ScoreBadge score={null} />);
    expect(screen.getByText("Unscored")).toBeInTheDocument();

    rerender(<ScoreBadge score={88.6} />);
    expect(screen.getByText(/88\.6%/)).toBeInTheDocument();
  });
});
