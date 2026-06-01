"use client";

import { useTheme } from "@/components/ThemeProvider";

type Props = {
  className?: string;
  compact?: boolean;
};

export function ThemeToggle({ className = "", compact = false }: Props) {
  const { theme, setTheme } = useTheme();
  const dark = theme === "dark";
  const nextTheme = dark ? "light" : "dark";

  return (
    <button
      type="button"
      className={`theme-toggle${dark ? " theme-toggle--dark" : " theme-toggle--light"}${compact ? " theme-toggle--compact" : ""} ${className}`.trim()}
      aria-label={dark ? "切换为浅色主题" : "切换为深色主题"}
      aria-pressed={dark}
      title={dark ? "当前为深色主题，点击切换浅色" : "当前为浅色主题，点击切换深色"}
      onClick={() => setTheme(nextTheme)}
    >
      <span className="theme-toggle-track" aria-hidden="true">
        <span className="theme-toggle-option theme-toggle-option--light">
          <span className="theme-toggle-glyph theme-toggle-glyph--light" />
        </span>
        <span className="theme-toggle-thumb" />
        <span className="theme-toggle-option theme-toggle-option--dark">
          <span className="theme-toggle-glyph theme-toggle-glyph--dark" />
        </span>
      </span>
    </button>
  );
}
