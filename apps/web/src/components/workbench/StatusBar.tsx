"use client";

import type { ReactNode } from "react";
import { useAuth } from "@/components/AuthProvider";
import { useTheme } from "@/components/ThemeProvider";
import { roleLabel } from "@/lib/auth";
import type { AuthUser } from "@/lib/auth";

interface StatusBarProps {
  user: AuthUser | null;
  bookTitle?: string;
  chapterTitle?: string;
  wordCount?: number;
  generating?: boolean;
  trailing?: ReactNode;
}

export function StatusBar({
  user,
  bookTitle,
  chapterTitle,
  wordCount,
  generating = false,
  trailing,
}: StatusBarProps) {
  const { logout } = useAuth();
  const { theme, setTheme } = useTheme();

  return (
    <div className="status-bar" role="contentinfo" aria-label="状态栏">
      {/* Left: Book/Chapter Info */}
      <div className="status-bar-left">
        {bookTitle && (
          <span className="status-bar-book">
            {bookTitle}
            {chapterTitle && (
              <>
                <span className="status-bar-separator">/</span>
                <span className="status-bar-chapter">{chapterTitle}</span>
              </>
            )}
          </span>
        )}
        {wordCount !== undefined && (
          <span className="status-bar-words">
            {wordCount.toLocaleString()} 字
          </span>
        )}
      </div>

      {/* Center: Generation Status */}
      <div className="status-bar-center">
        {generating && (
          <span className="status-bar-generating">
            <span className="status-bar-spinner" aria-hidden="true" />
            生成中...
          </span>
        )}
      </div>

      {/* Right: User Info, Theme Toggle, Logout */}
      <div className="status-bar-right">
        {trailing}
        {/* Theme Toggle */}
        <div className="status-bar-theme" role="group" aria-label="外观主题">
          <button
            type="button"
            className={`status-bar-theme-btn${theme === "light" ? " status-bar-theme-btn--active" : ""}`}
            aria-pressed={theme === "light"}
            title="浅色主题"
            onClick={() => setTheme("light")}
          >
            浅
          </button>
          <button
            type="button"
            className={`status-bar-theme-btn${theme === "dark" ? " status-bar-theme-btn--active" : ""}`}
            aria-pressed={theme === "dark"}
            title="深色主题"
            onClick={() => setTheme("dark")}
          >
            深
          </button>
          <button
            type="button"
            className={`status-bar-theme-btn${theme === "system" ? " status-bar-theme-btn--active" : ""}`}
            aria-pressed={theme === "system"}
            title="跟随系统外观"
            onClick={() => setTheme("system")}
          >
            系
          </button>
        </div>

        {/* User Info */}
        {user && (
          <div className="status-bar-user" title={user.email}>
            <span className="status-bar-avatar" aria-hidden="true">
              {(user.display_name || user.email).slice(0, 1).toUpperCase()}
            </span>
            <span className="status-bar-user-info">
              <span className="status-bar-user-name">
                {user.display_name || user.email}
              </span>
              <span className="status-bar-user-role">
                {roleLabel(user.role)}
              </span>
            </span>
          </div>
        )}

        {/* Logout Button */}
        {user && (
          <button
            type="button"
            className="status-bar-logout"
            onClick={() => void logout()}
            aria-label="退出登录"
          >
            退出
          </button>
        )}
      </div>
    </div>
  );
}
