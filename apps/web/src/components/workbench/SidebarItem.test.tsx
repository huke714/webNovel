import { render, screen } from "@testing-library/react";
import { SidebarItem } from "./SidebarItem";

// Mock Next.js navigation
jest.mock("next/navigation", () => ({
  usePathname: () => "/books/1",
}));

describe("SidebarItem", () => {
  it("renders with icon and label when not collapsed", () => {
    render(
      <SidebarItem
        icon={<span data-testid="test-icon">Icon</span>}
        label="写作"
        href="/books/1"
        collapsed={false}
      />
    );

    expect(screen.getByTestId("test-icon")).toBeInTheDocument();
    expect(screen.getByText("写作")).toBeInTheDocument();
  });

  it("renders only icon when collapsed", () => {
    render(
      <SidebarItem
        icon={<span data-testid="test-icon">Icon</span>}
        label="写作"
        href="/books/1"
        collapsed={true}
      />
    );

    expect(screen.getByTestId("test-icon")).toBeInTheDocument();
    expect(screen.queryByText("写作")).not.toBeInTheDocument();
  });

  it("renders as a link when href is provided", () => {
    render(
      <SidebarItem
        icon={<span>Icon</span>}
        label="写作"
        href="/books/1"
        collapsed={false}
      />
    );

    const link = screen.getByRole("link");
    expect(link).toHaveAttribute("href", "/books/1");
  });

  it("renders as a button when onClick is provided", () => {
    const handleClick = jest.fn();
    render(
      <SidebarItem
        icon={<span>Icon</span>}
        label="AI小说诊断"
        onClick={handleClick}
        collapsed={false}
      />
    );

    const button = screen.getByRole("button");
    expect(button).toBeInTheDocument();
    button.click();
    expect(handleClick).toHaveBeenCalled();
  });

  it("shows active state when active prop is true", () => {
    render(
      <SidebarItem
        icon={<span>Icon</span>}
        label="写作"
        href="/books/1"
        active={true}
        collapsed={false}
      />
    );

    const link = screen.getByRole("link");
    expect(link).toHaveClass("sidebar-item--active");
  });

  it("detects active state from pathname when href matches", () => {
    render(
      <SidebarItem
        icon={<span>Icon</span>}
        label="写作"
        href="/books/1"
        collapsed={false}
      />
    );

    const link = screen.getByRole("link");
    expect(link).toHaveClass("sidebar-item--active");
  });

  it("has correct aria-label when collapsed", () => {
    render(
      <SidebarItem
        icon={<span>Icon</span>}
        label="AI小说诊断"
        onClick={() => {}}
        collapsed={true}
      />
    );

    const button = screen.getByRole("button");
    expect(button).toHaveAttribute("aria-label", "AI小说诊断");
  });
});
