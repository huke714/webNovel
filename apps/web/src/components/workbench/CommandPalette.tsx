"use client";

import { useEffect, useMemo, useState } from "react";

export type WorkbenchCommand = {
  id: string;
  label: string;
  hint?: string;
  shortcut?: string;
  action: () => void;
};

type Props = {
  open: boolean;
  commands: WorkbenchCommand[];
  onClose: () => void;
};

export function CommandPalette({ open, commands, onClose }: Props) {
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);

  useEffect(() => {
    if (open) {
      setQuery("");
      setSelectedIndex(0);
    }
  }, [open]);

  const visibleCommands = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return commands;
    return commands.filter((command) => `${command.label} ${command.hint || ""}`.toLowerCase().includes(q));
  }, [commands, query]);

  useEffect(() => {
    if (!open) return;
    setSelectedIndex((idx) => Math.min(idx, Math.max(visibleCommands.length - 1, 0)));
  }, [open, visibleCommands.length]);

  if (!open) return null;

  const runCommand = (command: WorkbenchCommand | undefined) => {
    if (!command) return;
    command.action();
    onClose();
  };

  return (
    <div className="command-palette-overlay" role="presentation" onMouseDown={onClose}>
      <div className="command-palette" role="dialog" aria-modal="true" aria-label="工作台命令" onMouseDown={(e) => e.stopPropagation()}>
        <input
          autoFocus
          className="command-palette-input"
          placeholder="搜索命令，例如：写作、诊断、导出"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              onClose();
            } else if (e.key === "ArrowDown") {
              e.preventDefault();
              setSelectedIndex((idx) => Math.min(idx + 1, visibleCommands.length - 1));
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              setSelectedIndex((idx) => Math.max(idx - 1, 0));
            } else if (e.key === "Enter") {
              e.preventDefault();
              runCommand(visibleCommands[selectedIndex]);
            }
          }}
        />
        <div className="command-list" role="listbox">
          {visibleCommands.map((command, idx) => (
            <button
              key={command.id}
              type="button"
              className={`command-item${idx === selectedIndex ? " is-selected" : ""}`}
              onMouseEnter={() => setSelectedIndex(idx)}
              onClick={() => runCommand(command)}
              role="option"
              aria-selected={idx === selectedIndex}
            >
              <span>
                <strong>{command.label}</strong>
                {command.hint ? <small>{command.hint}</small> : null}
              </span>
              {command.shortcut ? <kbd>{command.shortcut}</kbd> : null}
            </button>
          ))}
          {visibleCommands.length === 0 ? <p className="command-empty">没有匹配的命令</p> : null}
        </div>
      </div>
    </div>
  );
}
