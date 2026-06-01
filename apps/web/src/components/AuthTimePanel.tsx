"use client";

import { type CSSProperties, useEffect, useMemo, useState } from "react";

const monthLabels = ["一月", "二月", "三月", "四月", "五月", "六月", "七月", "八月", "九月", "十月", "十一月", "十二月"];
const calendarWeekDays = ["一", "二", "三", "四", "五", "六", "日"];
const clockNumbers = Array.from({ length: 12 }, (_, index) => index + 1);
const clockTicks = Array.from({ length: 60 }, (_, index) => index);
const timePanelModeStorageKey = "auth-time-panel-mode";

type AuthTimePanelProps = {
  className?: string;
};

type TimePanelMode = "dial" | "world";

export function AuthTimePanel({ className }: AuthTimePanelProps) {
  const [now, setNow] = useState<Date | null>(null);
  const [mode, setMode] = useState<TimePanelMode>("dial");

  useEffect(() => {
    const updateNow = () => setNow(new Date());
    updateNow();

    const timer = window.setInterval(updateNow, 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    const storedMode = window.localStorage.getItem(timePanelModeStorageKey);
    if (storedMode === "dial" || storedMode === "world") {
      setMode(storedMode);
    }
  }, []);

  const calendarDays = useMemo(() => (now ? getCalendarDays(now) : []), [now]);
  const hourAngle = now ? (now.getHours() % 12) * 30 + now.getMinutes() * 0.5 : 0;
  const minuteAngle = now ? now.getMinutes() * 6 + now.getSeconds() * 0.1 : 0;
  const secondAngle = now ? now.getSeconds() * 6 : 0;
  const clockStyle = {
    "--auth-hour-angle": `${hourAngle}deg`,
    "--auth-minute-angle": `${minuteAngle}deg`,
    "--auth-second-angle": `${secondAngle}deg`,
  } as CSSProperties;
  const dateText = now ? `${now.getFullYear()}年${padClock(now.getMonth() + 1)}月${padClock(now.getDate())}日` : "同步日期中";
  const timeText = now ? `${padClock(now.getHours())}:${padClock(now.getMinutes())}:${padClock(now.getSeconds())}` : "--:--:--";
  const shortTimeText = now ? `${padClock(now.getHours())}:${padClock(now.getMinutes())}` : "--:--";
  const timeZone = now ? Intl.DateTimeFormat().resolvedOptions().timeZone || "LOCAL" : "LOCAL";
  const timeMessage = now ? getTimeMessage(now.getHours()) : "正在同步本地时间。";
  const switchMode = (nextMode: TimePanelMode) => {
    setMode(nextMode);
    window.localStorage.setItem(timePanelModeStorageKey, nextMode);
  };

  return (
    <section className={`auth-gate-time${className ? ` ${className}` : ""}`} aria-label="当前日期与时间">
      <div className="auth-time-style-switch" aria-label="切换时间样式">
        <button type="button" className={mode === "dial" ? "is-active" : ""} onClick={() => switchMode("dial")}>
          时钟
        </button>
        <button type="button" className={mode === "world" ? "is-active" : ""} onClick={() => switchMode("world")}>
          时区
        </button>
      </div>

      {mode === "dial" ? (
        <div className="auth-time-dashboard" suppressHydrationWarning>
          <div className="auth-analog-clock" style={clockStyle} aria-label={`当前时间 ${timeText}`}>
            <div className="auth-clock-bezel" aria-hidden>
              {clockTicks.map((tick) => (
                <span
                  key={tick}
                  className={`auth-clock-tick${tick % 5 === 0 ? " auth-clock-tick--major" : ""}`}
                  style={{ "--tick-angle": `${tick * 6}deg` } as CSSProperties}
                />
              ))}
              {clockNumbers.map((number) => (
                <span
                  key={number}
                  className="auth-clock-number"
                  style={{ "--number-angle": `${number * 30}deg` } as CSSProperties}
                >
                  {number}
                </span>
              ))}
              <span className="auth-clock-hand auth-clock-hand--hour" />
              <span className="auth-clock-hand auth-clock-hand--minute" />
              <span className="auth-clock-hand auth-clock-hand--second" />
              <span className="auth-clock-pin" />
            </div>
            <p className="auth-clock-digital">{timeText}</p>
          </div>

          <div className="auth-calendar-panel">
            <div className="auth-calendar-head">
              <span>{now ? monthLabels[now.getMonth()] : "同步中"}</span>
            </div>
            <div className="auth-calendar-weekdays" aria-hidden>
              {calendarWeekDays.map((day) => (
                <span key={day}>{day}</span>
              ))}
            </div>
            <div className="auth-calendar-grid" aria-label={dateText}>
              {calendarDays.map((day, index) =>
                day ? (
                  <span key={`${day}-${index}`} className={`auth-calendar-day${now && day === now.getDate() ? " is-today" : ""}`}>
                    {day}
                  </span>
                ) : (
                  <span key={`empty-${index}`} className="auth-calendar-day auth-calendar-day--empty" />
                )
              )}
            </div>
          </div>
        </div>
      ) : (
        <div className="auth-world-time-dashboard" suppressHydrationWarning>
          <div className="auth-world-time-map" aria-hidden>
            <span className="auth-world-map-land auth-world-map-land--americas" />
            <span className="auth-world-map-land auth-world-map-land--eurasia" />
            <span className="auth-world-map-land auth-world-map-land--africa" />
            <span className="auth-world-map-land auth-world-map-land--australia" />
            <span className="auth-world-time-curve" />
            <span className="auth-world-time-marker" />
          </div>
          <div className="auth-world-time-content">
            <span className="auth-world-time-arrow" aria-hidden>
              ✦
            </span>
            <p className="auth-world-time-clock">{shortTimeText}</p>
            <p className="auth-world-time-zone">{timeZone}</p>
            <p className="auth-world-time-date">{dateText}</p>
          </div>
        </div>
      )}
      <p className="auth-gate-time-message" suppressHydrationWarning>
        💫 {timeMessage}
      </p>
    </section>
  );
}

function padClock(value: number) {
  return String(value).padStart(2, "0");
}

function getCalendarDays(date: Date) {
  const year = date.getFullYear();
  const month = date.getMonth();
  const firstDay = new Date(year, month, 1).getDay();
  const leadingEmptyDays = (firstDay + 6) % 7;
  const daysInMonth = new Date(year, month + 1, 0).getDate();

  return [...Array.from<undefined>({ length: leadingEmptyDays }), ...Array.from({ length: daysInMonth }, (_, index) => index + 1)];
}

function getTimeMessage(hour: number) {
  if (hour < 6) return "夜已经很深了，保存灵感后也要让大脑休息。";
  if (hour < 9) return "早安，新的世界线正在展开，先给自己一点从容。";
  if (hour < 12) return "上午适合推进主线，愿今天的码字手感稳定在线。";
  if (hour < 14) return "午间到了，补充能量后再继续调度世界线。";
  if (hour < 18) return "下午是梳理剧情的好时间，稳稳写下关键转折。";
  if (hour < 22) return "夜幕降临，适合沉浸创作，也记得留一点时间放松。";
  return "今天已经走到尾声，整理灵感后早点休息。";
}
