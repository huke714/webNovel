"use client";

type Props = {
  active: boolean;
  onToggle: () => void;
};

export function ZenModeToggle({ active, onToggle }: Props) {
  return (
    <button
      type="button"
      className={`zen-mode-toggle${active ? " zen-mode-toggle--active" : ""}`}
      onClick={onToggle}
      aria-pressed={active}
      title="禅模式 (Ctrl+P)"
    >
      {active ? "退出禅模式" : "禅模式"}
    </button>
  );
}
