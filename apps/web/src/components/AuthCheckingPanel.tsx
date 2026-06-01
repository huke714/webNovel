"use client";

import { type CSSProperties, useEffect, useRef, useState } from "react";

const STATUS_NOTES = [
  "正在校验登录状态…",
  "正在读取会话凭证…",
  "正在同步创作空间…",
  "正在校准世界线稳定性…",
];

const SCAN_STEPS = [
  { key: "core", label: "AI CORE" },
  { key: "auth", label: "AUTH KEY" },
  { key: "stability", label: "WORLD STABILITY" },
] as const;

type AuthCheckingPanelProps = {
  className?: string;
};

type StepState = "done" | "active" | "pending";

function stepState(index: number, activeIndex: number): StepState {
  if (index < activeIndex) return "done";
  if (index === activeIndex) return "active";
  return "pending";
}

export function AuthCheckingPanel({ className }: AuthCheckingPanelProps) {
  const [noteIndex, setNoteIndex] = useState(0);
  const [progress, setProgress] = useState(4);
  const [stability, setStability] = useState(93.6);
  const [activeIndex, setActiveIndex] = useState(1);
  const [authSynced, setAuthSynced] = useState(false);
  const rafRef = useRef<number>();

  useEffect(() => {
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reducedMotion) {
      setProgress(76);
      setStability(98.2);
      setAuthSynced(true);
      setActiveIndex(3);
      return;
    }

    let mounted = true;
    const start = performance.now();

    const tick = (now: number) => {
      if (!mounted) return;
      const elapsed = now - start;
      const t = Math.min(elapsed / 3600, 1);
      const eased = 1 - (1 - t) ** 2.6;
      const breathe = Math.sin(elapsed / 280) * (1 - t) * 0.9;

      setProgress(4 + (84 - 4) * eased + breathe);

      if (elapsed < 1100) {
        setActiveIndex(1);
      } else if (elapsed < 2400) {
        setActiveIndex(2);
        setAuthSynced(true);
        const ramp = Math.min((elapsed - 1100) / 1500, 1);
        setStability(Math.round((93.6 + 4.6 * ramp) * 10) / 10);
      } else {
        setActiveIndex(3);
        setStability(98.2);
        setAuthSynced(true);
      }

      if (t < 1) {
        rafRef.current = requestAnimationFrame(tick);
      }
    };

    rafRef.current = requestAnimationFrame(tick);

    const noteTimer = window.setInterval(() => {
      setNoteIndex((index) => (index + 1) % STATUS_NOTES.length);
    }, 2200);

    return () => {
      mounted = false;
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      window.clearInterval(noteTimer);
    };
  }, []);

  const panelStyle = {
    "--auth-check-progress": `${Math.min(progress, 90)}%`,
  } as CSSProperties;

  const stepValue = (key: (typeof SCAN_STEPS)[number]["key"]) => {
    if (key === "core") return "ONLINE";
    if (key === "auth") return authSynced ? "SYNCED" : "VERIFYING";
    return `${stability.toFixed(1)}%`;
  };

  return (
    <section
      className={`auth-card auth-console-card card auth-console-card--checking auth-check-panel${className ? ` ${className}` : ""}`}
      style={panelStyle}
      aria-live="polite"
      aria-busy="true"
    >
      <div className="auth-console-card-aura" aria-hidden />

      <div className="auth-check-beacon" aria-hidden>
        <span className="auth-check-beacon-halo" />
        <span className="auth-check-beacon-sweep" />
        <span className="auth-check-beacon-orbit" />
        <span className="auth-check-beacon-core">α</span>
      </div>

      <header className="auth-gate-status-head auth-check-head">
        <p className="auth-kicker">WORLD LINE α-01</p>
        <h1>正在校验身份</h1>
        <p className="auth-subtitle">正在接入时间流控制台，准备同步你的创作空间。</p>
      </header>

      <ol className="auth-gate-scan-list auth-check-steps" aria-label="校验进度">
        {SCAN_STEPS.map((step, index) => {
          const state = stepState(index, activeIndex);
          const isAuthVerifying = step.key === "auth" && !authSynced;

          return (
            <li
              key={step.key}
              className={`auth-check-step auth-check-step--${state}`}
              style={{ "--step-i": index } as CSSProperties}
            >
              <span className="auth-check-step-rail" aria-hidden>
                <span className="auth-check-step-dot" />
                {index < SCAN_STEPS.length - 1 ? <span className="auth-check-step-line" /> : null}
              </span>
              <span className="auth-check-step-body">
                <strong>{step.label}</strong>
                <em className={`auth-check-step-value${isAuthVerifying ? " is-verifying" : ""}`}>
                  {stepValue(step.key)}
                  {isAuthVerifying ? (
                    <span className="auth-check-dots" aria-hidden>
                      <span />
                      <span />
                      <span />
                    </span>
                  ) : null}
                </em>
              </span>
            </li>
          );
        })}
      </ol>

      <div
        className="auth-gate-progress auth-check-progress"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(progress)}
        aria-label="校验进度"
      >
        <div className="auth-check-progress-track">
          <span className="auth-check-progress-fill" />
          <span className="auth-check-progress-cap" aria-hidden />
          <span className="auth-check-progress-shimmer" aria-hidden />
        </div>
      </div>

      <p className="auth-gate-status-note auth-check-note">
        <span key={noteIndex} className="auth-check-note-line">
          {STATUS_NOTES[noteIndex]}
        </span>
      </p>
    </section>
  );
}
