"use client";

import { Component, type ErrorInfo, type ReactNode } from "react";

type Props = {
  children: ReactNode;
  /** Context label shown in the fallback UI */
  label?: string;
  onReset?: () => void;
};

type State = {
  error: Error | null;
};

export class WorkbenchErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("[WorkbenchErrorBoundary]", this.props.label, error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <div className="workbench-error card" role="alert">
          <p className="panel-kicker">{this.props.label || "工作台"}</p>
          <h2 className="panel-title">界面加载出错</h2>
          <p className="panel-subtitle">{this.state.error.message || "未知错误"}</p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              this.setState({ error: null });
              this.props.onReset?.();
            }}
          >
            重试
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
