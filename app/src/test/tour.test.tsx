import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Tour } from "@/components/bx/Tour";

vi.mock("@/components/bx/Lattice", () => ({ Lattice: () => <div data-testid="tour-visual" /> }));

describe("First-launch tour", () => {
  beforeEach(() => { localStorage.clear(); });

  it("does not appear again after the user finishes it", async () => {
    const first = render(<Tour />);
    expect(await screen.findByRole("dialog", { name: "How to use BRUXEON" })).toBeInTheDocument();
    for (let i = 0; i < 3; i++) fireEvent.click(screen.getByRole("button", { name: "NEXT" }));
    fireEvent.click(screen.getByRole("button", { name: "START ENCRYPTING" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    first.unmount();
    render(<Tour />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
