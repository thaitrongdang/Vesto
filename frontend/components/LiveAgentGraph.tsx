"use client";

import React from "react";
import {
  CheckCircle2,
  Circle,
  Cpu,
  Loader2,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from "lucide-react";

export type NodeStatus = "idle" | "running" | "done" | "retry" | "error";

export interface AgentPipelineState {
  status: "idle" | "streaming" | "completed" | "error";
  nodes: Record<string, NodeStatus>;
  retryCount: number;
  stage1ErrorsCaught: number;
  criticPassed: boolean | null;
  latencyMs: number | null;
  logs: string[];
}

export const INITIAL_PIPELINE_STATE: AgentPipelineState = {
  status: "idle",
  nodes: {
    router: "idle",
    quant_fa: "idle",
    hybrid_rag: "idle",
    news: "idle",
    quant_ta: "idle",
    synthesizer: "idle",
    critic: "idle",
  },
  retryCount: 0,
  stage1ErrorsCaught: 0,
  criticPassed: null,
  latencyMs: null,
  logs: [],
};

const PIPELINE_STEPS: { id: string; label: string; sub: string }[] = [
  { id: "router", label: "Router", sub: "Planner" },
  { id: "quant_fa", label: "2A · VAS Quant", sub: "100% Python" },
  { id: "hybrid_rag", label: "2B · Hybrid RAG", sub: "Qdrant + Rerank" },
  { id: "news", label: "2C · VN News", sub: "CafeF/Vietstock" },
  { id: "quant_ta", label: "2D · Polars TA", sub: "Cycle/Ichi/VSA" },
  { id: "synthesizer", label: "Synthesizer", sub: "FA × TA Memo" },
  { id: "critic", label: "2-Stage Critic", sub: "<20ms Py + LLM" },
];

function StatusIcon({ status }: { status: NodeStatus }) {
  switch (status) {
    case "running":
      return (
        <Loader2
          className="h-3.5 w-3.5 animate-spin text-brand"
          aria-hidden="true"
        />
      );
    case "done":
      return (
        <CheckCircle2 className="h-3.5 w-3.5 text-bull" aria-hidden="true" />
      );
    case "retry":
      return (
        <RefreshCw className="h-3.5 w-3.5 text-warn" aria-hidden="true" />
      );
    case "error":
      return <XCircle className="h-3.5 w-3.5 text-bear" aria-hidden="true" />;
    default:
      return (
        <Circle className="h-3.5 w-3.5 text-inkMuted/60" aria-hidden="true" />
      );
  }
}

export function LiveAgentGraph({
  pipeline,
}: {
  pipeline: AgentPipelineState;
}) {
  return (
    <div className="rounded border border-borderSubtle bg-surface px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Cpu className="h-4 w-4 text-brand" aria-hidden="true" />
          <h3 className="text-xs font-semibold uppercase tracking-wider text-inkPrimary">
            LangGraph Multi-Agent Execution (Live SSE)
          </h3>
        </div>

        <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
          {pipeline.stage1ErrorsCaught > 0 && (
            <span className="rounded border border-warn/40 bg-warn/15 px-2 py-0.5 text-warn">
              Stage 1 chặn {pipeline.stage1ErrorsCaught} lỗi toán học
            </span>
          )}
          {pipeline.retryCount > 0 && (
            <span className="rounded border border-warn/40 bg-warn/10 px-2 py-0.5 text-warn">
              Self-Correction Retry: {pipeline.retryCount}/2
            </span>
          )}
          {pipeline.criticPassed === true && (
            <span className="inline-flex items-center gap-1 rounded border border-bull/40 bg-bull/15 px-2 py-0.5 text-bull">
              <ShieldCheck className="h-3 w-3" aria-hidden="true" />
              2-Stage Critic PASSED
            </span>
          )}
          {pipeline.latencyMs !== null && (
            <span className="text-inkMuted">
              {(pipeline.latencyMs / 1000).toFixed(2)}s
            </span>
          )}
        </div>
      </div>

      {/* 7-Node Horizontal Pipeline Rail */}
      <div className="mt-2.5 grid grid-cols-2 gap-1.5 sm:grid-cols-4 lg:grid-cols-7">
        {PIPELINE_STEPS.map((step) => {
          const st = pipeline.nodes[step.id] ?? "idle";
          const borderClass =
            st === "running"
              ? "border-brand bg-brand/10"
              : st === "done"
                ? "border-bull/40 bg-bull/10"
                : st === "retry"
                  ? "border-warn/50 bg-warn/10"
                  : st === "error"
                    ? "border-bear/50 bg-bear/10"
                    : "border-borderSubtle bg-canvas/60";

          return (
            <div
              key={step.id}
              className={`flex items-center gap-2 rounded border px-2.5 py-1.5 transition-colors ${borderClass}`}
            >
              <StatusIcon status={st} />
              <div className="min-w-0">
                <div className="truncate text-[11px] font-semibold text-inkPrimary">
                  {step.label}
                </div>
                <div className="truncate text-[10px] text-inkMuted">
                  {step.sub}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {pipeline.logs.length > 0 && (
        <div className="mt-2 truncate rounded bg-canvas/80 px-2.5 py-1 font-mono text-[11px] text-inkMuted">
          › {pipeline.logs[pipeline.logs.length - 1]}
        </div>
      )}
    </div>
  );
}
