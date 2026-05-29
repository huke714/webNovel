import { render, screen, fireEvent, act } from "@testing-library/react";
import { Sidebar } from "./Sidebar";

// Mock Next.js navigation
const mockPathname = jest.fn();
jest.mock("next/navigation", () => ({
  usePathname: () => mockPathname(),
}));

// Mock window dimensions
const mockWindowSize = (width: number, height: number) => {
  Object.defineProperty(window, "innerWidth", {
    writable: true,
    configurable: true,
    value: width,
  });
  Object.defineProperty(window, "innerHeight", {
    writable: true,
    configurable: true,
    value: height,
  });
};

// Helper to trigger resize event
const triggerResize = () => {
  act(() => {
    window.dispatchEvent(new Event("resize"));
  });
};

describe("Sidebar", () => {
  beforeEach(() => {
    mockPathname.mockReturnValue("/");
    // Reset to desktop size
    mockWindowSize(1024, 768);
  });

  it("renders bookshelf item", () => {
    render(
      <Sidebar collapsed={false} onCollapsedChange={() => {}} />
    );

    expect(screen.getByText("书架")).toBeInTheDocument();
  });

  it("renders book-specific navigation when bookId is provided", () => {
    render(
      <Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />
    );

    expect(screen.getByText("书架")).toBeInTheDocument();
    expect(screen.getByText("写作")).toBeInTheDocument();
    expect(screen.getByText("结构")).toBeInTheDocument();
    expect(screen.getByText("设定")).toBeInTheDocument();
  });

  it("does not render book-specific nav when no bookId", () => {
    render(
      <Sidebar collapsed={false} onCollapsedChange={() => {}} />
    );

    expect(screen.queryByText("写作")).not.toBeInTheDocument();
    expect(screen.queryByText("结构")).not.toBeInTheDocument();
  });

  it("shows secondary section toggle when bookId is provided", () => {
    render(
      <Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />
    );

    // The toggle button exists
    const toggleButton = screen.getByRole("button", { name: /展开更多功能|收起更多功能/i });
    expect(toggleButton).toBeInTheDocument();
  });

  it("expands secondary items on toggle click", () => {
    render(
      <Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />
    );

    // Initially, secondary items are not visible (they need to be toggled or sidebar must be expanded)
    const toggleButton = screen.getByRole("button", { name: /展开更多功能|收起更多功能/i });
    
    // Click to expand
    fireEvent.click(toggleButton);
    
    expect(screen.getByText("设置")).toBeInTheDocument();
    expect(screen.queryByText("AI小说诊断")).not.toBeInTheDocument();
  });

  it("has collapsed class when collapsed prop is true", () => {
    const { container } = render(
      <Sidebar collapsed={true} onCollapsedChange={() => {}} />
    );

    const nav = container.querySelector("nav");
    expect(nav).toHaveClass("sidebar--collapsed");
  });

  it("does not show AI diagnosis in sidebar secondary", () => {
    render(<Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />);
    const toggleButton = screen.getByRole("button", { name: /展开更多功能|收起更多功能/i });
    fireEvent.click(toggleButton);
    expect(screen.queryByText("AI小说诊断")).not.toBeInTheDocument();
  });

  it("highlights active path correctly", () => {
    mockPathname.mockReturnValue("/books/1");
    
    render(
      <Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />
    );

    // Writing link should be active
    const writingLink = screen.getByRole("link", { name: /写作/ });
    expect(writingLink).toHaveClass("sidebar-item--active");
  });

  it("highlights bookshelf when on root path", () => {
    mockPathname.mockReturnValue("/");
    
    render(
      <Sidebar collapsed={false} onCollapsedChange={() => {}} />
    );

    const bookshelfLink = screen.getByRole("link", { name: /书架/ });
    expect(bookshelfLink).toHaveClass("sidebar-item--active");
  });

  // Responsive behavior tests
  describe("responsive behavior", () => {
    it("shows bottom navigation class on mobile portrait", () => {
      mockWindowSize(375, 667); // iPhone portrait
      const { container } = render(
        <Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />
      );

      triggerResize();

      const nav = container.querySelector("nav");
      expect(nav).toHaveClass("sidebar--mobile-bottom");
    });

    it("shows landscape sidebar class on mobile landscape", () => {
      mockWindowSize(667, 375); // iPhone landscape
      const { container } = render(
        <Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />
      );

      triggerResize();

      const nav = container.querySelector("nav");
      expect(nav).toHaveClass("sidebar--mobile-landscape");
    });

    it("shows expanded sidebar on mobile landscape orientation", () => {
      mockWindowSize(667, 375); // iPhone landscape
      render(
        <Sidebar collapsed={true} onCollapsedChange={() => {}} bookId="1" />
      );

      triggerResize();

      // On mobile landscape, even with collapsed=true, we should see all navigation items
      // because the sidebar is expanded in landscape mode
      expect(screen.getByText("书架")).toBeInTheDocument();
      expect(screen.getByText("写作")).toBeInTheDocument();
      expect(screen.getByText("结构")).toBeInTheDocument();
    });

    it("hides secondary navigation on mobile portrait bottom nav", () => {
      mockWindowSize(375, 667); // iPhone portrait
      render(
        <Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />
      );

      triggerResize();

      // Secondary section toggle should not be present in bottom nav
      const toggleButton = screen.queryByRole("button", { name: /展开更多功能|收起更多功能/i });
      expect(toggleButton).not.toBeInTheDocument();
    });

    it("switches to desktop sidebar when viewport width exceeds 768px", () => {
      // Start mobile
      mockWindowSize(375, 667);
      const { container, rerender } = render(
        <Sidebar collapsed={false} onCollapsedChange={() => {}} />
      );

      triggerResize();

      let nav = container.querySelector("nav");
      expect(nav).toHaveClass("sidebar--mobile-bottom");

      // Resize to desktop
      mockWindowSize(1024, 768);
      triggerResize();

      nav = container.querySelector("nav");
      expect(nav).not.toHaveClass("sidebar--mobile-bottom");
      expect(nav).not.toHaveClass("sidebar--mobile-landscape");
    });

    it("responds to orientation change events", () => {
      mockWindowSize(375, 667); // Portrait
      const { container } = render(
        <Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />
      );

      triggerResize();

      let nav = container.querySelector("nav");
      expect(nav).toHaveClass("sidebar--mobile-bottom");

      // Simulate orientation change to landscape
      act(() => {
        mockWindowSize(667, 375);
        window.dispatchEvent(new Event("orientationchange"));
        // The component uses setTimeout after orientationchange
        jest.advanceTimersByTime(150);
      });

      nav = container.querySelector("nav");
      expect(nav).toHaveClass("sidebar--mobile-landscape");
    });
  });
});
