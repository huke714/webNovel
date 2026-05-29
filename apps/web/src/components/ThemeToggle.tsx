"use client";

import { useTheme } from "@/components/ThemeProvider";
import type { ThemePreference } from "@/lib/theme";

const OPTIONS: { value: ThemePreference; label: string; title: string }[] = [
  { value: "light", label: "浅色", title: "浅色主题" },
  { value: "dark", label: "深色", title: "深色主题" },
  { value: "system", label: "系统", title: "跟随系统外观" },
];

type Props = {
  className?: string;
  compact?: boolean;
};

export function ThemeToggle({ className = "", compact = false }: Props) {
  const { theme, setTheme } = useTheme();

  return (
    <div
      className={`theme-toggle${compact ? " theme-toggle--compact" : ""} ${className}`.trim()}
      role="group"
      aria-label="外观主题"
    >
      {OPTIONS.map((opt) => (
        <button
          key={opt.value}
          type="button"
          className={`theme-toggle-btn${theme === opt.value ? " theme-toggle-btn--active" : ""}`}
          aria-pressed={theme === opt.value}
          title={opt.title}
          onClick={() => setTheme(opt.value)}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}
