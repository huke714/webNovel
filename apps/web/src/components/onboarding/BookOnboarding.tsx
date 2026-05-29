"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";
import { AiKeyConfig } from "@/components/AiKeyConfig";

type Step = "key" | "world" | "outline" | "done";

type Props = {
  bookId: string;
  bookTitle: string;
  open: boolean;
  onClose: () => void;
};

export function BookOnboarding({ bookId, bookTitle, open, onClose }: Props) {
  const router = useRouter();
  const action = useActionFeedback();
  const [step, setStep] = useState<Step>("key");
  const [aiReady, setAiReady] = useState(false);
  const busy = action.status?.phase === "loading";

  if (!open) return null;

  const generateWorld = async () => {
    await action.run(
      "正在生成世界观…",
      async () => {
        await api.post(`/books/${bookId}/world/generate`);
        setStep("outline");
      },
      "世界观已就绪"
    );
  };

  const generateOutline = async () => {
    await action.run(
      "正在生成全书大纲…",
      async () => {
        await api.post(`/books/${bookId}/outline/generate`, {
          chapter_count: 30,
          user_feedback: "",
        });
        setStep("done");
      },
      "大纲已生成"
    );
  };

  const finish = () => {
    onClose();
    router.push(`/books/${bookId}`);
  };

  return (
    <div className="command-palette-overlay" role="presentation" onMouseDown={() => !busy && onClose()}>
      <div
        className="command-palette book-onboarding"
        role="dialog"
        aria-modal="true"
        aria-labelledby="onboarding-title"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <header className="shortcuts-help__header">
          <div>
            <p className="panel-kicker">开书向导</p>
            <h2 id="onboarding-title" className="panel-title">
              《{bookTitle}》
            </h2>
            <p className="panel-subtitle">三步完成设定，即可进入首章写作。</p>
          </div>
        </header>
        <ActionStatusBar status={action.status} onDismiss={action.clear} />

        <ol className="book-onboarding__steps">
          <li
            className={
              step === "key"
                ? "book-onboarding__step--active"
                : ["world", "outline", "done"].includes(step)
                  ? "book-onboarding__step--done"
                  : ""
            }
          >
            <span>1</span> 配置 AI
          </li>
          <li
            className={
              step === "world"
                ? "book-onboarding__step--active"
                : ["outline", "done"].includes(step)
                  ? "book-onboarding__step--done"
                  : ""
            }
          >
            <span>2</span> 世界观
          </li>
          <li className={step === "outline" ? "book-onboarding__step--active" : step === "done" ? "book-onboarding__step--done" : ""}>
            <span>3</span> 大纲
          </li>
        </ol>

        {step === "key" ? (
          <section className="book-onboarding__panel">
            <p>连接 AI 后，向导可自动生成世界观与章节大纲。</p>
            <AiKeyConfig embedded onSaved={() => setAiReady(true)} />
            <div className="actions-row">
              <BusyButton className="btn btn-primary" disabled={busy} onClick={() => setStep("world")}>
                {aiReady ? "下一步" : "跳过，稍后配置"}
              </BusyButton>
            </div>
          </section>
        ) : null}

        {step === "world" ? (
          <section className="book-onboarding__panel">
            <p>根据梗概生成力量体系、势力与时代背景摘要。</p>
            <BusyButton className="btn btn-primary" busy={busy} busyLabel="生成中…" onClick={generateWorld}>
              AI 整理世界观
            </BusyButton>
            <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => setStep("outline")}>
              跳过
            </button>
          </section>
        ) : null}

        {step === "outline" ? (
          <section className="book-onboarding__panel">
            <p>生成全书章节结构与推进卡占位。</p>
            <BusyButton className="btn btn-primary" busy={busy} busyLabel="生成中…" onClick={generateOutline}>
              AI 生成大纲
            </BusyButton>
            <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => setStep("done")}>
              跳过
            </button>
          </section>
        ) : null}

        {step === "done" ? (
          <section className="book-onboarding__panel">
            <p>设定已就绪，进入写作台开始第一章。</p>
            <BusyButton className="btn btn-primary" onClick={finish}>
              开始写作
            </BusyButton>
          </section>
        ) : null}
      </div>
    </div>
  );
}
