"use client";

import type { CSSProperties } from "react";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/components/AuthProvider";
import { ThemeToggle } from "@/components/ThemeToggle";

const THEME_CHARS = ["读", "不", "如", "写"];

const PARTICLES = Array.from({ length: 32 }, (_, i) => ({
  left: `${(i * 37 + 11) % 94 + 3}%`,
  top: `${(i * 53 + 19) % 88 + 6}%`,
  delay: `${(i % 10) * 0.35}s`,
  dur: `${3.5 + (i % 6) * 0.8}s`,
  size: 1.5 + (i % 5) * 0.5,
}));

const WATERMARK_COUNT = 6;
const WATERMARK_SWEEP_MS = Math.round(22000 / WATERMARK_COUNT);
const WATERMARK_SCAN_MS = 1800;
const WATERMARK_SCAN_START = -28;
const WATERMARK_SCAN_END = 128;
const WATERMARK_SWEEP_ORDER = [0, 1, 5, 3, 2, 4];

const WATERMARK_SOURCE_TEXT =
  "世界线编辑器章节伏笔钩子爽点人物成长因果长篇记忆剧情转折暗线设定卷章墨笔书页星光晨曦山海城门秘境遗迹契约仙途灵韵术法符印智策王朝真相生机新篇追更燃点开篇收束";

const WATERMARK_BLOCKED_GLYPHS = new Set([
  "死",
  "亡",
  "杀",
  "血",
  "鬼",
  "魔",
  "妖",
  "兽",
  "禁",
  "冲",
  "突",
  "破",
  "恶",
  "邪",
  "毒",
  "尸",
  "灾",
  "祸",
  "仇",
  "恨",
  "怨",
  "怒",
  "悲",
  "伤",
  "痛",
  "苦",
  "哭",
  "泪",
  "孤",
  "怖",
  "恐",
]);

const WATERMARK_GLYPHS = Array.from(new Set(WATERMARK_SOURCE_TEXT)).filter(
  (glyph) => !WATERMARK_BLOCKED_GLYPHS.has(glyph),
);

const FEATURES = [
  { title: "章节诊断", desc: "统一检查设定连贯、节奏与章节卡兑现" },
  { title: "章节卡", desc: "每章明确事件、冲突、收益与钩子" },
  { title: "节奏修正", desc: "生成后检查推进、爽点与弱钩子" },
  { title: "长篇记忆", desc: "结合世界观、人物、伏笔与前文摘要" },
  { title: "全书分析", desc: "统计规则通过率与风险章节" },
  { title: "导出训练", desc: "支持正文导出与训练数据沉淀" },
];

const CHAR_DRIFT = [
  { rot: -4, y: 0 },
  { rot: 3, y: -6 },
  { rot: -2, y: 4 },
  { rot: 5, y: -3 },
];

function WorldlinesSvg() {
  return (
    <svg className="hero-splash-worldlines" viewBox="0 0 1200 800" preserveAspectRatio="xMidYMid slice" aria-hidden>
      <defs>
        <linearGradient id="wl-gold" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="rgba(201,162,39,0)" />
          <stop offset="40%" stopColor="rgba(201,162,39,0.35)" />
          <stop offset="100%" stopColor="rgba(201,162,39,0)" />
        </linearGradient>
        <linearGradient id="wl-violet" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="rgba(140,90,220,0)" />
          <stop offset="50%" stopColor="rgba(140,90,220,0.25)" />
          <stop offset="100%" stopColor="rgba(140,90,220,0)" />
        </linearGradient>
      </defs>
      <path
        className="hero-splash-wl hero-splash-wl--1"
        d="M-40,420 C180,280 320,520 520,380 S880,180 1240,320"
        fill="none"
        stroke="url(#wl-gold)"
        strokeWidth="1.2"
      />
      <path
        className="hero-splash-wl hero-splash-wl--2"
        d="M-60,520 C200,620 380,340 600,480 S920,640 1260,440"
        fill="none"
        stroke="url(#wl-violet)"
        strokeWidth="1"
      />
      <path
        className="hero-splash-wl hero-splash-wl--3"
        d="M80,120 C280,200 420,60 640,140 S980,40 1180,160"
        fill="none"
        stroke="rgba(255,200,120,0.2)"
        strokeWidth="0.8"
        strokeDasharray="4 12"
      />
      <path
        className="hero-splash-wl hero-splash-wl--4"
        d="M200,680 C400,560 560,720 760,600 S1000,500 1150,640"
        fill="none"
        stroke="rgba(201,162,39,0.15)"
        strokeWidth="0.6"
      />
      <circle className="hero-splash-node hero-splash-node--a" cx="520" cy="380" r="4" />
      <circle className="hero-splash-node hero-splash-node--b" cx="600" cy="480" r="3" />
      <circle className="hero-splash-node hero-splash-node--c" cx="640" cy="140" r="3.5" />
    </svg>
  );
}

type Props = {
  mode?: "landing" | "loading";
  loadingHint?: string;
};

type WatermarkSlot = {
  current: string;
  previous?: string;
  scanId: number;
};

function pickRandomWatermarks() {
  const glyphs = [...WATERMARK_GLYPHS];

  for (let i = glyphs.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [glyphs[i], glyphs[j]] = [glyphs[j], glyphs[i]];
  }

  return glyphs.slice(0, WATERMARK_COUNT);
}

function createWatermarkSlots(glyphs: string[]) {
  return glyphs.map((current, index) => ({ current, scanId: index }));
}

function pickNextWatermark(current: WatermarkSlot[]) {
  const visibleGlyphs = current.map((slot) => slot.current);
  const candidates = WATERMARK_GLYPHS.filter((glyph) => !visibleGlyphs.includes(glyph));
  const pool = candidates.length > 0 ? candidates : WATERMARK_GLYPHS;
  return pool[Math.floor(Math.random() * pool.length)];
}

function easeScanProgress(progress: number) {
  return progress < 0.5 ? 4 * progress ** 3 : 1 - (-2 * progress + 2) ** 3 / 2;
}

function setWatermarkScanPosition(node: HTMLSpanElement | null | undefined, scanX: number) {
  node?.style.setProperty("--scan-x", `${scanX}%`);
}

export function HeroSplash({ mode = "landing", loadingHint = "正在展开世界线…" }: Props) {
  const isLanding = mode === "landing";
  const normalizedLoadingHint = loadingHint.replace(/(?:\.{1,3}|…)+$/, "");
  const [watermarks, setWatermarks] = useState<WatermarkSlot[]>(() =>
    createWatermarkSlots(WATERMARK_GLYPHS.slice(0, WATERMARK_COUNT)),
  );
  const [sweptWatermarkIndex, setSweptWatermarkIndex] = useState<number | null>(null);
  const watermarkRefs = useRef<Array<HTMLSpanElement | null>>([]);
  const { user } = useAuth();

  useEffect(() => {
    setWatermarks(createWatermarkSlots(pickRandomWatermarks()));
    setSweptWatermarkIndex(null);

    if (isLanding || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      return undefined;
    }

    let sweepOrderIndex = -1;
    let scanFrame: number | undefined;

    const sweepNextWatermark = () => {
      if (scanFrame) {
        window.cancelAnimationFrame(scanFrame);
      }

      sweepOrderIndex = (sweepOrderIndex + 1) % WATERMARK_SWEEP_ORDER.length;
      const sweepIndex = WATERMARK_SWEEP_ORDER[sweepOrderIndex];
      const sweptNode = watermarkRefs.current[sweepIndex];
      setWatermarkScanPosition(sweptNode, WATERMARK_SCAN_START);
      setSweptWatermarkIndex(sweepIndex);

      setWatermarks((current) =>
        current.map((slot, index) =>
          index === sweepIndex
            ? {
                current: pickNextWatermark(current),
                previous: slot.current,
                scanId: slot.scanId + WATERMARK_COUNT,
              }
            : slot,
        ),
      );

      const startedAt = window.performance.now();
      const scan = (now: number) => {
        const progress = Math.min((now - startedAt) / WATERMARK_SCAN_MS, 1);
        const easedProgress = easeScanProgress(progress);
        const scanX = WATERMARK_SCAN_START + (WATERMARK_SCAN_END - WATERMARK_SCAN_START) * easedProgress;
        setWatermarkScanPosition(sweptNode, scanX);

        if (progress < 1) {
          scanFrame = window.requestAnimationFrame(scan);
          return;
        }

        setWatermarks((current) =>
          current.map((slot, index) =>
            index === sweepIndex
              ? {
                  current: slot.current,
                  scanId: slot.scanId,
                }
              : slot,
          ),
        );
        setSweptWatermarkIndex(null);
        setWatermarkScanPosition(sweptNode, WATERMARK_SCAN_START);
      };

      scanFrame = window.requestAnimationFrame(scan);
    };

    const changeTimer = window.setInterval(sweepNextWatermark, WATERMARK_SWEEP_MS);

    return () => {
      window.clearInterval(changeTimer);
      if (scanFrame) {
        window.cancelAnimationFrame(scanFrame);
      }
    };
  }, [isLanding]);

  return (
    <div
      className={`hero-splash${isLanding ? " hero-splash--landing" : " hero-splash--loading"}`}
      aria-busy={!isLanding}
      aria-label={isLanding ? "首页" : "页面加载中"}
    >
      <div className="hero-splash-bg" aria-hidden>
        <WorldlinesSvg />
        <div className="hero-splash-aurora" />
        <div className="hero-splash-orb hero-splash-orb--a" />
        <div className="hero-splash-orb hero-splash-orb--b" />
        <div className="hero-splash-orb hero-splash-orb--c" />
        <div className="hero-splash-watermarks">
          {watermarks.map((slot, i) => (
            <span
              ref={(node) => {
                watermarkRefs.current[i] = node;
              }}
              key={`watermark-${i}`}
              className={`hero-splash-watermark${sweptWatermarkIndex === i ? " hero-splash-watermark--swept" : ""}`}
              style={{ "--wm-i": i } as CSSProperties}
            >
              <span
                key={`watermark-old-${slot.scanId}`}
                className="hero-splash-watermark-layer hero-splash-watermark-layer--old"
              >
                {slot.previous ?? slot.current}
              </span>
              {slot.previous ? (
                <span
                  key={`watermark-new-${slot.scanId}`}
                  className="hero-splash-watermark-layer hero-splash-watermark-layer--new"
                >
                  {slot.current}
                </span>
              ) : null}
            </span>
          ))}
        </div>
        <div className="hero-splash-particles">
          {PARTICLES.map((p) => (
            <span
              key={p.left + p.top}
              className="hero-splash-particle"
              style={
                {
                  left: p.left,
                  top: p.top,
                  width: p.size,
                  height: p.size,
                  animationDelay: p.delay,
                  animationDuration: p.dur,
                } as CSSProperties
              }
            />
          ))}
        </div>
        <div className="hero-splash-ink" />
        <div className="hero-splash-vignette" />
      </div>

      {isLanding ? (
        <div className="hero-splash-theme">
          <ThemeToggle compact />
        </div>
      ) : null}

      <div className="hero-splash-content">
        <p className="hero-splash-brand">世界线编辑器</p>

        <h1 className="hero-splash-title" aria-label="读不如写，动笔的你就是下一个江南">
          <span className="hero-splash-mega" aria-hidden>
            {THEME_CHARS.map((ch, i) => (
              <span
                key={ch}
                className="hero-splash-char"
                style={
                  {
                    animationDelay: `${0.15 + i * 0.12}s`,
                    "--char-rot": `${CHAR_DRIFT[i].rot}deg`,
                    "--char-y": `${CHAR_DRIFT[i].y}px`,
                  } as CSSProperties
                }
              >
                {ch}
              </span>
            ))}
          </span>
          <span className="hero-splash-line hero-splash-line--2">
            <span className="hero-splash-line-prefix">动笔的你就是下一个</span>
            <span className="hero-splash-name-wrap">
              <em className="hero-splash-name">江南</em>
              <span className="hero-splash-name-halo" aria-hidden />
            </span>
            <span className="hero-splash-exclaim">！</span>
          </span>
        </h1>

        {isLanding ? (
          <>
            <p className="hero-splash-sub">
              每一次落笔，都是一条尚未被写定的分叉。
              <br />
              <span className="hero-splash-sub-accent">在无限可能里，编织属于你的故事线</span>
            </p>
            <div className="hero-splash-actions">
              <Link href={user ? "/" : "/login"} className="btn btn-primary hero-splash-cta hero-splash-cta--primary">
                <span className="hero-splash-cta-shine" aria-hidden />
                {user ? "进入工作台" : "登录开始写作"}
                <span className="hero-splash-cta-arrow" aria-hidden>
                  →
                </span>
              </Link>
              <Link href={user ? "/" : "/login"} className="btn btn-ghost hero-splash-cta">
                {user ? "打开书架" : "使用邀请账号登录"}
              </Link>
            </div>
            <section className="hero-splash-features" aria-label="核心能力">
              <p className="hero-splash-features-label">核心能力</p>
              <ul className="hero-splash-features-grid">
                {FEATURES.map((f, i) => (
                  <li
                    key={f.title}
                    className="hero-splash-feature"
                    style={{ animationDelay: `${0.85 + i * 0.07}s` }}
                  >
                    <span className="hero-splash-feature-title">{f.title}</span>
                    <span className="hero-splash-feature-desc">{f.desc}</span>
                  </li>
                ))}
              </ul>
            </section>
          </>
        ) : (
          <div className="hero-splash-loader-wrap" role="status" aria-live="polite">
            <div className="hero-splash-loader-track" role="progressbar" aria-valuetext={loadingHint}>
              <span className="hero-splash-loader-bar" />
            </div>
            <p className="hero-splash-loading-text">{normalizedLoadingHint}</p>
          </div>
        )}
      </div>

      {isLanding ? <footer className="hero-splash-footer">写作没有标准答案，只有下一条世界线</footer> : null}
    </div>
  );
}
