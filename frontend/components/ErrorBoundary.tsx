"use client";

import React from "react";
import { AlertTriangle, RotateCcw } from "lucide-react";

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  ErrorBoundaryState
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      message: error.message || "Đã xảy ra lỗi hiển thị không mong muốn.",
    };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div
          role="alert"
          className="mx-auto my-8 max-w-lg rounded border border-bear/40 bg-surface p-6 text-center"
        >
          <AlertTriangle
            className="mx-auto h-8 w-8 text-bear"
            aria-hidden="true"
          />
          <h2 className="mt-2 text-sm font-semibold text-inkPrimary">
            Không thể hiển thị mô-đun này
          </h2>
          <p className="mt-1 text-xs text-inkSecondary">{this.state.message}</p>
          <button
            type="button"
            onClick={() => this.setState({ hasError: false, message: "" })}
            className="mt-4 inline-flex items-center gap-1.5 rounded border border-brand/40 bg-brand/15 px-3 py-1.5 text-xs font-semibold text-brand hover:bg-brand/25"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Tải lại giao diện</span>
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
