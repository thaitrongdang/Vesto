"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { FileUp, Play, Square } from "lucide-react";
import { ByodUploadModal } from "./ByodUploadModal";
import { FilingViewerPane } from "./FilingViewerPane";
import { IchimokuChart } from "./IchimokuChart";
import {
  INITIAL_PIPELINE_STATE,
  LiveAgentGraph,
  type AgentPipelineState,
} from "./LiveAgentGraph";
import { MemoAndChatPane, type ChatTurn } from "./MemoAndChatPane";
import {
  IS_REMOTE_BACKEND,
  fetchChartPayload,
  fetchFilingChunk,
  streamCopilotChat,
  streamFullAnalysis,
} from "@/lib/api";
import {
  FALLBACK_FILING_CHUNKS,
  buildFallbackChartPayload,
  buildFallbackInvestmentMemo,
} from "@/lib/fallbackData";
import {
  formatConfluenceRating,
  formatPriceVnd,
  formatWeinsteinStage,
} from "@/lib/format";
import type {
  ChartPayloadResponse,
  FilingChunkResponse,
  SSECriticAuditEvent,
  TimeframeParam,
} from "@/lib/types";

function buildLivePreBriefMemo(
  ticker: string,
  chartData: ChartPayloadResponse | null,
  targetYear: number
): string {
  if (!chartData) {
    return `## Sẵn sàng Thẩm định FA × TA — ${ticker} (FY${targetYear})

Bấm nút **Chạy thẩm định FA × TA (SSE)** ở thanh công cụ phía trên để kích hoạt 4 worker song song (*VAS Quant*, *Qdrant Hybrid RAG + Cohere Rerank 3.5*, *CafeF/Vietstock News*, *Polars TA*) và lớp kiểm toán **2-Stage Critic**.

Bạn cũng có thể bấm nhanh vào các nguồn chứng cứ định lượng sống: [CITE:FA_VAS] [CITE:TA_POLARS] [CITE:NEWS_FEED]`;
  }

  const s = chartData.trade_setup;
  const reasonsMd = chartData.confluence_reasons
    .map((r) => `- ${r}`)
    .join("\n");

  return `## Tóm tắt Định lượng Trực tuyến — ${ticker} (As of ${chartData.as_of_date})

> Chế độ **Auto-Sync Live**: Các thông số kỹ thuật dưới đây đồng bộ trực tiếp từ **Polars TA Engine** trên Render & Neon Postgres. Bấm **Chạy thẩm định FA × TA (SSE)** để sinh bản Memo đầy đủ tích hợp BCTC kiểm toán FY${targetYear} & Tin tức.

### 1. Hiện trạng Kỹ thuật & Hợp lưu (Zero LLM Math)
- **Chu kỳ Tuần (Weinstein):** ${formatWeinsteinStage(chartData.cycle.weekly_stage)} [CITE:TA_POLARS]
- **Vị thế Mây Ichimoku:** \`${chartData.ichimoku.price_vs_kumo}\` (${chartData.ichimoku.current_kumo_color === "BULLISH_GREEN" ? "Mây Xanh" : "Mây Đỏ"}) [CITE:TA_POLARS]
- **Vùng giá tham chiếu ATR(${formatPriceVnd(s.atr_14)}):** Entry **${formatPriceVnd(s.entry_low)} – ${formatPriceVnd(s.entry_high)}** · Stop-Loss **${formatPriceVnd(s.stop_loss)}** · TP1/TP2 **${formatPriceVnd(s.target_1)} / ${formatPriceVnd(s.target_2)}** (R:R **1:${s.risk_reward_ratio.toFixed(2)}**) [CITE:TA_POLARS]
- **Đối chiếu nhanh cơ sở dữ liệu sống:** Bảng tỷ số VAS TT200 [CITE:FA_VAS] · Tin tức VN mới nhất [CITE:NEWS_FEED]

### 2. Luận điểm Hợp lưu Định lượng (\`${chartData.confluence_rating}\`)
${reasonsMd}`;
}
interface WorkstationTabProps {
  ticker: string;
  isLiveBackend: boolean;
  onBackendAlive: () => void;
  onLatestCriticAudit: (audit: SSECriticAuditEvent) => void;
}

export function WorkstationTab({
  ticker,
  isLiveBackend,
  onBackendAlive,
  onLatestCriticAudit,
}: WorkstationTabProps) {
  const [timeframe, setTimeframe] = useState<TimeframeParam>("1D");
  const [targetYear, setTargetYear] = useState<number>(2025);
  const [chartData, setChartData] = useState<ChartPayloadResponse | null>(null);

  const [pipeline, setPipeline] = useState<AgentPipelineState>(
    INITIAL_PIPELINE_STATE
  );
  const [generatedMemo, setGeneratedMemo] = useState<string | null>(null);
  const [threadId, setThreadId] = useState<string>(
    () => `vesto-${ticker.toLowerCase()}-${Date.now().toString(36)}`
  );

  // Click-to-Verify state
  const [activeChunkId, setActiveChunkId] = useState<string | null>(null);
  const [activeChunk, setActiveChunk] = useState<FilingChunkResponse | null>(
    null
  );
  const [isChunkLoading, setIsChunkLoading] = useState<boolean>(false);
  const [chunkError, setChunkError] = useState<string | null>(null);

  // Multi-turn Copilot Chat state
  const [chatTurns, setChatTurns] = useState<ChatTurn[]>([]);
  const [isChatStreaming, setIsChatStreaming] = useState<boolean>(false);

  // BYOD Modal
  const [isByodOpen, setIsByodOpen] = useState<boolean>(false);

  const streamAbortRef = useRef<AbortController | null>(null);

  // Load chart data whenever ticker or timeframe changes (derived loading avoids cascading renders)
  useEffect(() => {
    let mounted = true;

    async function loadChart() {
      try {
        const res = await fetchChartPayload(ticker, timeframe);
        if (mounted) {
          setChartData(res);
          if (!isLiveBackend) onBackendAlive();
        }
      } catch {
        if (mounted) setChartData(buildFallbackChartPayload(ticker, timeframe));
      }
    }

    void loadChart();
    return () => {
      mounted = false;
    };
  }, [ticker, timeframe, isLiveBackend, onBackendAlive]);

  const isChartLoading =
    chartData === null ||
    chartData.ticker !== ticker.toUpperCase() ||
    chartData.timeframe !== timeframe;

  useEffect(() => {
    return () => {
      streamAbortRef.current?.abort();
    };
  }, []);

  const handleCitationClick = useCallback(
    async (chunkId: string) => {
      setActiveChunkId(chunkId);
      setIsChunkLoading(true);
      setChunkError(null);
      try {
        const res = await fetchFilingChunk(ticker, targetYear, chunkId);
        setActiveChunk(res);
      } catch {
        // Never mask real live 404s with client mock data; only use fallback in offline demo mode
        if (!isLiveBackend && !IS_REMOTE_BACKEND) {
          const fallback = FALLBACK_FILING_CHUNKS[chunkId];
          if (fallback) {
            setActiveChunk(fallback);
            return;
          }
        }
        setActiveChunk(null);
        setChunkError(
          `Không tìm thấy chứng từ '${chunkId}' cho ${ticker} FY${targetYear} trên máy chủ.`
        );
      } finally {
        setIsChunkLoading(false);
      }
    },
    [ticker, targetYear, isLiveBackend]
  );

  const runDemoPipelineFallback = useCallback(
    (selectedTicker: string) => {
      const sequence = [
        "router",
        "quant_fa",
        "hybrid_rag",
        "news",
        "quant_ta",
        "synthesizer",
        "critic",
      ];
      setPipeline({
        ...INITIAL_PIPELINE_STATE,
        status: "streaming",
        nodes: { ...INITIAL_PIPELINE_STATE.nodes, router: "running" },
        logs: [`[Demo] Khởi chạy luồng thẩm định FA × TA cho ${selectedTicker}...`],
      });

      sequence.forEach((node, idx) => {
        setTimeout(() => {
          setPipeline((prev) => {
            const nextNodes = { ...prev.nodes, [node]: "done" as const };
            const upcoming = sequence[idx + 1];
            if (upcoming) nextNodes[upcoming] = "running";
            const finished = idx === sequence.length - 1;
            return {
              ...prev,
              status: finished ? "completed" : "streaming",
              nodes: nextNodes,
              criticPassed: finished ? true : prev.criticPassed,
              latencyMs: finished ? 1840 : prev.latencyMs,
              logs: [
                ...prev.logs,
                finished
                  ? `[Critic] Stage 1 (<20ms/$0) & Stage 2 PASSED — 0 lỗi số liệu.`
                  : `[${node}] Hoàn tất phân tích dữ liệu chuẩn VAS/Polars.`,
              ],
            };
          });
          if (idx === sequence.length - 1) {
            setGeneratedMemo(buildFallbackInvestmentMemo(selectedTicker));
            onLatestCriticAudit({
              job_id: "demo-audit",
              stage1_passed: true,
              critic_passed: true,
              retry_count: 0,
              stage1_errors_caught: 0,
              issues_count: 0,
              critic_issues: [],
            });
          }
        }, 260 * (idx + 1));
      });
    },
    [onLatestCriticAudit]
  );

  const handleRunFullAnalysis = async () => {
    streamAbortRef.current?.abort();
    const controller = new AbortController();
    streamAbortRef.current = controller;

    if (!isLiveBackend && !IS_REMOTE_BACKEND) {
      runDemoPipelineFallback(ticker);
      return;
    }

    setPipeline({
      ...INITIAL_PIPELINE_STATE,
      status: "streaming",
      nodes: { ...INITIAL_PIPELINE_STATE.nodes, router: "running" },
      logs: [`Kết nối SSE /api/v1/analyze/stream cho ${ticker} FY${targetYear}...`],
    });

    try {
      await streamFullAnalysis(
        {
          ticker,
          target_year: targetYear,
          thread_id: threadId,
        },
        {
          onJobStarted: (ev) => {
            if (!isLiveBackend) onBackendAlive();
            setThreadId(ev.thread_id);
            setPipeline((prev) => ({
              ...prev,
              logs: [...prev.logs, `Job ${ev.job_id.slice(0, 8)} started.`],
            }));
          },
          onNodeUpdate: (ev) => {
            setPipeline((prev) => {
              const nextNodes = { ...prev.nodes, [ev.node]: "done" as const };
              if (ev.node === "router") {
                nextNodes.quant_fa = "running";
                nextNodes.hybrid_rag = "running";
                nextNodes.news = "running";
                nextNodes.quant_ta = "running";
              }
              return {
                ...prev,
                nodes: nextNodes,
                logs: [...prev.logs, ...(ev.execution_logs || [])],
              };
            });
          },
          onCriticAudit: (ev) => {
            onLatestCriticAudit(ev);
            setPipeline((prev) => ({
              ...prev,
              retryCount: ev.retry_count,
              stage1ErrorsCaught: ev.stage1_errors_caught,
              criticPassed: ev.critic_passed,
              nodes: {
                ...prev.nodes,
                critic: ev.critic_passed ? "done" : "retry",
              },
              logs: [
                ...prev.logs,
                ev.critic_passed
                  ? "2-Stage Critic PASSED."
                  : `Critic phát hiện ${ev.issues_count} lỗi — kích hoạt Self-Correction.`,
              ],
            }));
          },
          onFinalReport: (ev) => {
            setGeneratedMemo(ev.draft_markdown);
            setPipeline((prev) => ({
              ...prev,
              status: "completed",
              criticPassed: ev.critic_passed,
              retryCount: ev.retry_count,
              stage1ErrorsCaught: ev.stage1_errors_caught,
              latencyMs: ev.latency_ms,
              nodes: {
                router: "done",
                quant_fa: "done",
                hybrid_rag: "done",
                news: "done",
                quant_ta: "done",
                synthesizer: "done",
                critic: ev.critic_passed ? "done" : "error",
              },
            }));
          },
          onError: (ev) => {
            setPipeline((prev) => ({
              ...prev,
              status: "error",
              logs: [...prev.logs, `Lỗi SSE: ${ev.message}`],
            }));
          },
        },
        controller.signal
      );
    } catch {
      if (!controller.signal.aborted) {
        runDemoPipelineFallback(ticker);
      }
    }
  };

  const handleSendChat = async (query: string) => {
    const nowLabel = new Date().toLocaleTimeString("vi-VN", {
      hour: "2-digit",
      minute: "2-digit",
    });
    setChatTurns((prev) => [
      ...prev,
      {
        id: `u-${Date.now()}`,
        role: "user",
        content: query,
        timestamp: nowLabel,
      },
    ]);
    setIsChatStreaming(true);

    if (!isLiveBackend && !IS_REMOTE_BACKEND) {
      setTimeout(() => {
        const citeId =
          ticker === "HPG" ? "HPG_2025_P007_TBL01" : "FPT_2025_P009_TBL01";
        setChatTurns((prev) => [
          ...prev,
          {
            id: `a-${Date.now()}`,
            role: "assistant",
            content:
              ticker === "HPG"
                ? `Theo BCTC hợp nhất kiểm toán FY2025, **HPG** đạt OCF **17,365.86 tỷ VND**, nhưng chi CapEx cho Dung Quất 2 đạt **25,748.32 tỷ VND** khiến FCF tạm thời âm **-8,382.46 tỷ VND** [CITE:${citeId}]. Tỷ lệ D/E vẫn kiểm soát ở **0.70x**.`
                : `Theo BCTC kiểm toán FY2025, **${ticker}** duy trì chất lượng dòng tiền rất lành mạnh với OCF đạt **10,136.04 tỷ VND**, FCF đạt **5,038.12 tỷ VND** sau CapEx AI Factory, ROE **28.27%** và D/E chỉ **0.4817x** [CITE:${citeId}] [CITE:FPT_2025_P005_TBL01].`,
            timestamp: nowLabel,
            criticPassed: true,
          },
        ]);
        setIsChatStreaming(false);
      }, 450);
      return;
    }

    try {
      let finalAnswer = "";
      let criticOk: boolean | null = null;
      await streamCopilotChat(
        {
          thread_id: threadId,
          user_query: query,
          ticker,
          target_year: targetYear,
        },
        {
          onCriticAudit: (ev) => {
            onLatestCriticAudit(ev);
          },
          onFinalReport: (ev) => {
            finalAnswer = ev.draft_markdown;
            criticOk = ev.critic_passed;
          },
          onError: (ev) => {
            finalAnswer = `Hệ thống gặp lỗi khi xử lý câu hỏi: ${ev.message}`;
            criticOk = false;
          },
        }
      );

      setChatTurns((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          content:
            finalAnswer ||
            "Không nhận được phản hồi từ hệ thống LangGraph. Vui lòng thử lại.",
          timestamp: nowLabel,
          criticPassed: criticOk,
        },
      ]);
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Kết nối SSE bị gián đoạn.";
      setChatTurns((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          content: `Không thể gọi /api/v1/chat/stream: ${msg}`,
          timestamp: nowLabel,
          criticPassed: false,
        },
      ]);
    } finally {
      setIsChatStreaming(false);
    }
  };

  const confluenceMeta = formatConfluenceRating(chartData?.confluence_rating);
  const displayedMemo =
    generatedMemo ??
    (isLiveBackend || IS_REMOTE_BACKEND
      ? buildLivePreBriefMemo(ticker, chartData, targetYear)
      : buildFallbackInvestmentMemo(ticker));

  return (
    <section
      id="panel-workstation"
      role="tabpanel"
      aria-labelledby="tab-workstation"
      className="space-y-4"
    >
      {/* Top Workstation Command Strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-borderSubtle bg-surface px-4 py-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="font-mono text-lg font-bold text-inkPrimary">
            {ticker}
          </span>
          <span
            className={`rounded border px-2 py-0.5 text-[11px] font-semibold ${confluenceMeta.badgeClass}`}
          >
            {confluenceMeta.labelVi}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1.5 rounded border border-borderSubtle bg-canvas px-2.5 py-1 text-xs">
            <label htmlFor="ws-year-select" className="text-inkMuted">
              Năm BCTC
            </label>
            <select
              id="ws-year-select"
              value={targetYear}
              onChange={(e) => setTargetYear(Number(e.target.value))}
              className="bg-transparent font-mono font-semibold text-inkPrimary focus:outline-none"
            >
              <option value={2025} className="bg-surface">
                FY2025
              </option>
              <option value={2024} className="bg-surface">
                FY2024
              </option>
            </select>
          </div>

          <button
            type="button"
            onClick={() => setIsByodOpen(true)}
            className="inline-flex items-center gap-1.5 rounded border border-borderStrong bg-elevated px-3 py-1.5 text-xs font-medium text-inkPrimary transition-colors hover:border-brand/50"
          >
            <FileUp className="h-3.5 w-3.5 text-brand" aria-hidden="true" />
            <span>Upload BCTC PDF</span>
          </button>

          {pipeline.status === "streaming" ? (
            <button
              type="button"
              onClick={() => {
                streamAbortRef.current?.abort();
                setPipeline((prev) => ({ ...prev, status: "idle" }));
              }}
              className="inline-flex items-center gap-1.5 rounded border border-bear/50 bg-bear/15 px-3.5 py-1.5 text-xs font-semibold text-bear"
            >
              <Square className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Dừng luồng</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={handleRunFullAnalysis}
              className="inline-flex items-center gap-1.5 rounded bg-brand px-3.5 py-1.5 text-xs font-semibold text-canvas transition-opacity hover:opacity-90 focus:outline-none focus:ring-2 focus:ring-brand"
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Chạy thẩm định FA × TA (SSE)</span>
            </button>
          )}
        </div>
      </div>

      {/* Live Multi-Agent Execution Visualizer */}
      <LiveAgentGraph pipeline={pipeline} />

      {/* TradingView Lightweight Charts v5 Multi-Pane */}
      <IchimokuChart
        chartData={chartData}
        timeframe={timeframe}
        onTimeframeChange={setTimeframe}
        isLoading={isChartLoading}
      />

      {/* Split View: Memo + Copilot Chat (Left) & Click-to-Verify BCTC Viewer (Right) */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-12">
        <div className="md:col-span-7">
          <MemoAndChatPane
            ticker={ticker}
            threadId={threadId}
            memoMarkdown={displayedMemo}
            isMemoStreaming={pipeline.status === "streaming"}
            activeChunkId={activeChunkId}
            onCitationClick={handleCitationClick}
            chatTurns={chatTurns}
            isChatStreaming={isChatStreaming}
            onSendChat={handleSendChat}
          />
        </div>
        <div className="md:col-span-5">
          <FilingViewerPane
            chunk={activeChunk}
            isLoading={isChunkLoading}
            error={chunkError}
            onClear={() => {
              setActiveChunkId(null);
              setActiveChunk(null);
              setChunkError(null);
            }}
          />
        </div>
      </div>

      <ByodUploadModal
        key={ticker}
        isOpen={isByodOpen}
        defaultTicker={ticker}
        onClose={() => setIsByodOpen(false)}
      />
    </section>
  );
}
