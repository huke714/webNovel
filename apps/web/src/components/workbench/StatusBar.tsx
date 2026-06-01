"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useAuth } from "@/components/AuthProvider";
import { ThemeToggle } from "@/components/ThemeToggle";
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

type TimeOfDay = {
  key: "dawn" | "morning" | "forenoon" | "noon" | "afternoon" | "dusk" | "evening" | "night" | "sleep";
  emoji: string;
  label: string;
  title: string;
};

function getTimeOfDay(date: Date): TimeOfDay {
  const hour = date.getHours();

  if (hour < 5) {
    return { key: "sleep", emoji: "💤", label: "熟睡", title: "凌晨时段，适合好好休息" };
  }

  if (hour < 7) {
    return { key: "dawn", emoji: "🌅", label: "破晓", title: "天快亮了，灵感慢慢醒来" };
  }

  if (hour < 9) {
    return { key: "morning", emoji: "☀️", label: "早安", title: "早晨时段，适合开启新章节" };
  }

  if (hour < 11) {
    return { key: "forenoon", emoji: "🌤️", label: "上午", title: "上午时段，阳光刚刚好" };
  }

  if (hour < 13) {
    return { key: "noon", emoji: "🌞", label: "正午", title: "正午时段，太阳能量满格" };
  }

  if (hour < 17) {
    return { key: "afternoon", emoji: "🍵", label: "午后", title: "午后时段，适合慢慢打磨文字" };
  }

  if (hour < 19) {
    return { key: "dusk", emoji: "🌇", label: "黄昏", title: "黄昏时段，故事进入暖色调" };
  }

  if (hour < 21) {
    return { key: "evening", emoji: "🌙", label: "夜间", title: "夜间时段，月亮陪你写作" };
  }

  if (hour < 23) {
    return { key: "night", emoji: "🛌", label: "晚安", title: "睡前时段，记得放松眼睛" };
  }

  return { key: "sleep", emoji: "💤", label: "休息", title: "夜深了，适合收尾休息" };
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
  const [now, setNow] = useState<Date | null>(null);
  const timeOfDay = useMemo(() => (now ? getTimeOfDay(now) : null), [now]);

  useEffect(() => {
    setNow(new Date());
    const timer = window.setInterval(() => setNow(new Date()), 60_000);
    return () => window.clearInterval(timer);
  }, []);

  return (
    <div className="status-bar" role="contentinfo" aria-label="状态栏">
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

      <div className="status-bar-center">
        {generating && (
          <span className="status-bar-generating">
            <span className="status-bar-spinner" aria-hidden="true" />
            生成中...
          </span>
        )}
      </div>

      <div className="status-bar-right">
        {timeOfDay && (
          <span
            className={`status-bar-time status-bar-time--${timeOfDay.key}`}
            title={`${timeOfDay.title} · ${now?.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`}
            aria-label={timeOfDay.title}
          >
            <span className="status-bar-time-emoji" aria-hidden="true">
              {timeOfDay.emoji}
            </span>
            <span className="status-bar-time-label">{timeOfDay.label}</span>
          </span>
        )}
        {trailing}
        <ThemeToggle className="status-bar-theme" compact />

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
