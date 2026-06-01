import { render, screen, fireEvent, act } from "@testing-library/react";
import { Sidebar } from "./Sidebar";

const mockPathname = jest.fn();
jest.mock("next/navigation", () => ({
  usePathname: () => mockPathname(),
}));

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

const triggerResize = () => {
  act(() => {
    window.dispatchEvent(new Event("resize"));
  });
};

describe("Sidebar", () => {
  beforeEach(() => {
    mockPathname.mockReturnValue("/");
    mockWindowSize(1024, 768);
  });

  it("renders bookshelf item", () => {
    render(<Sidebar collapsed={false} onCollapsedChange={() => {}} />);
    expect(screen.getByText("书架")).toBeInTheDocument();
  });

  it("renders book-specific navigation when bookId is provided", () => {
    render(<Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />);

    expect(screen.getByText("书架")).toBeInTheDocument();
    expect(screen.getByText("写作")).toBeInTheDocument();
    expect(screen.getByText("结构")).toBeInTheDocument();
    expect(screen.getByText("设定")).toBeInTheDocument();
  });

  it("does not render book-specific nav when no bookId", () => {
    render(<Sidebar collapsed={false} onCollapsedChange={() => {}} />);

    expect(screen.queryByText("写作")).not.toBeInTheDocument();
    expect(screen.queryByText("结构")).not.toBeInTheDocument();
  });

  it("shows footer system items when bookId is provided", () => {
    render(
      <Sidebar
        collapsed={false}
        onCollapsedChange={() => {}}
        bookId="1"
        exportProps={{
          generatedCount: 1,
          chapterCount: 2,
          activeBtn: null,
          actionBusy: false,
          onExport: jest.fn(),
        }}
        importProps={{
          chapterCount: 2,
          activeBtn: null,
          actionBusy: false,
          onImport: jest.fn(),
        }}
      />
    );

    expect(screen.getByText("数据")).toBeInTheDocument();
    expect(screen.getByText("设置")).toBeInTheDocument();
    expect(screen.queryByText("导入")).not.toBeInTheDocument();
    expect(screen.queryByText("导出")).not.toBeInTheDocument();
  });

  it("has collapsed class when collapsed prop is true", () => {
    const { container } = render(<Sidebar collapsed={true} onCollapsedChange={() => {}} />);

    const nav = container.querySelector("nav");
    expect(nav).toHaveClass("sidebar--collapsed");
  });

  it("does not show AI diagnosis in sidebar", () => {
    render(<Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />);
    expect(screen.queryByText("AI小说诊断")).not.toBeInTheDocument();
  });

  it("highlights active path correctly", () => {
    mockPathname.mockReturnValue("/books/1");

    render(<Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />);

    const writingLink = screen.getByRole("link", { name: /写作/ });
    expect(writingLink).toHaveClass("sidebar-item--active");
  });

  it("highlights bookshelf when on root path", () => {
    mockPathname.mockReturnValue("/");

    render(<Sidebar collapsed={false} onCollapsedChange={() => {}} />);

    const bookshelfLink = screen.getByRole("link", { name: /书架/ });
    expect(bookshelfLink).toHaveClass("sidebar-item--active");
  });

  describe("responsive behavior", () => {
    it("shows bottom navigation class on mobile portrait", () => {
      mockWindowSize(375, 667);
      const { container } = render(<Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />);

      triggerResize();

      const nav = container.querySelector("nav");
      expect(nav).toHaveClass("sidebar--mobile-bottom");
    });

    it("shows landscape sidebar class on mobile landscape", () => {
      mockWindowSize(667, 375);
      const { container } = render(<Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />);

      triggerResize();

      const nav = container.querySelector("nav");
      expect(nav).toHaveClass("sidebar--mobile-landscape");
    });

    it("shows expanded sidebar on mobile landscape orientation", () => {
      mockWindowSize(667, 375);
      render(<Sidebar collapsed={true} onCollapsedChange={() => {}} bookId="1" />);

      triggerResize();

      expect(screen.getByText("书架")).toBeInTheDocument();
      expect(screen.getByText("写作")).toBeInTheDocument();
      expect(screen.getByText("结构")).toBeInTheDocument();
    });

    it("shows mobile overflow instead of footer on mobile portrait", () => {
      mockWindowSize(375, 667);
      render(<Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />);

      triggerResize();

      expect(screen.getByRole("button", { name: "更多" })).toBeInTheDocument();
      expect(screen.queryByText("设置")).not.toBeInTheDocument();
    });

    it("switches to desktop sidebar when viewport width exceeds 768px", () => {
      mockWindowSize(375, 667);
      const { container } = render(<Sidebar collapsed={false} onCollapsedChange={() => {}} />);

      triggerResize();

      let nav = container.querySelector("nav");
      expect(nav).toHaveClass("sidebar--mobile-bottom");

      mockWindowSize(1024, 768);
      triggerResize();

      nav = container.querySelector("nav");
      expect(nav).not.toHaveClass("sidebar--mobile-bottom");
      expect(nav).not.toHaveClass("sidebar--mobile-landscape");
    });

    it("responds to orientation change events", () => {
      jest.useFakeTimers();
      mockWindowSize(375, 667);
      const { container } = render(<Sidebar collapsed={false} onCollapsedChange={() => {}} bookId="1" />);

      triggerResize();

      let nav = container.querySelector("nav");
      expect(nav).toHaveClass("sidebar--mobile-bottom");

      act(() => {
        mockWindowSize(667, 375);
        window.dispatchEvent(new Event("orientationchange"));
        jest.advanceTimersByTime(150);
      });

      nav = container.querySelector("nav");
      expect(nav).toHaveClass("sidebar--mobile-landscape");
      jest.useRealTimers();
    });
  });
});
