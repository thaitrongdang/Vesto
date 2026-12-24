"use client";

import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  GitCompare,
  Scale,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { SafeMarkdown } from "./SafeMarkdown";
import { fetchForensicYoYDiff, fetchPeerComparison } from "@/lib/api";
import {
  buildFallbackPeerComparison,
  buildFallbackYoYDiff,
} from "@/lib/fallbackData";
import { formatBillionVnd, formatPct, formatRatio } from "@/lib/format";
import type {
  DiffChangeType,
  PeerComparisonReport,
  PeerMetricRow,
  SSECriticAuditEvent,
  YoYDiffReport,
} from "@/lib/types";

interface ForensicTabProps {
  ticker: string;
  latestCriticAudit: SSECriticAuditEvent | null;
}

const PEER_PRESETS: { label: string; tickers: string[] }[] = [
  { label: "CNTT: FPT vs CMG", tickers: ["FPT", "CMG"] },
  { label: "Thép: HPG vs HSG", tickers: ["HPG", "HSG"] },
  { label: "Bán lẻ: MWG vs PNJ", tickers: ["MWG", "PNJ"] },
  { label: "Test VAS Bank Guard: VCB vs FPT", tickers: ["VCB", "FPT"] },
];

function formatPeerCell(row: PeerMetricRow, value: number | null | undefined) {
  if (value === null || value === undefined) return "—";
  if (row.unit === "percent") {
    return formatPct(value, { fromDecimal: true, digits: 2 });
  }
  if (row.unit === "billion_vnd") {
    return formatBillionVnd(value);
  }
  return formatRatio(value, "x", 2);
}

function changeTypeMeta(type: DiffChangeType): {
  labelVi: string;
  badgeClass: string;
} {
  switch (type) {
    case "NEW_RISK_ADDED":
      return {
        labelVi: "Rủi ro mới phát sinh",
        badgeClass: "border-bear/40 bg-bear/15 text-bear",
      };
    case "TONE_SHIFT":
      return {
        labelVi: "Thay đổi giọng văn",
        badgeClass: "border-warn/40 bg-warn/15 text-warn",
      };
    case "RISK_REMOVED":
      return {
        labelVi: "Rủi ro đã gỡ bỏ",
        badgeClass: "border-bull/40 bg-bull/15 text-bull",
      };
  }
}

export function ForensicTab({
  ticker,
  latestCriticAudit,
}: ForensicTabProps) {
  const [yoyReport, setYoyReport] = useState<YoYDiffReport | null>(null);
  const [diffFilter, setDiffFilter] = useState<DiffChangeType | "ALL">("ALL");

  const [peerTickers, setPeerTickers] = useState<string[]>(() =>
    ticker === "HPG" ? ["HPG", "HSG"] : ["FPT", "CMG"]
  );
  const [customPeerInput, setCustomPeerInput] = useState<string>(() =>
    ticker === "HPG" ? "HPG, HSG" : "FPT, CMG"
  );
  const [peerState, setPeerState] = useState<{
    key: string;
    report: PeerComparisonReport;
  } | null>(null);

  const peerKey = peerTickers.join(",");

  useEffect(() => {
    let active = true;
    async function loadDiff() {
      try {
        const res = await fetchForensicYoYDiff(ticker, 2024, 2025);
        if (active) setYoyReport(res);
      } catch {
        if (active) setYoyReport(buildFallbackYoYDiff(ticker));
      }
    }
    void loadDiff();
    return () => {
      active = false;
    };
  }, [ticker]);

  useEffect(() => {
    let active = true;
    async function loadPeers() {
      try {
        const res = await fetchPeerComparison(peerTickers, 2025, "FY");
        if (active) setPeerState({ key: peerKey, report: res });
      } catch {
        if (active)
          setPeerState({
            key: peerKey,
            report: buildFallbackPeerComparison(peerTickers),
          });
      }
    }
    void loadPeers();
    return () => {
      active = false;
    };
  }, [peerKey, peerTickers]);

  const isYoyLoading = yoyReport === null || yoyReport.ticker !== ticker;
  const isPeerLoading = peerState === null || peerState.key !== peerKey;
  const peerReport = peerState?.report ?? null;

  const filteredDiffs = (yoyReport?.items ?? []).filter((item) =>
    diffFilter === "ALL" ? true : item.change_type === diffFilter
  );

  return (
    <section
      id="panel-forensic"
      role="tabpanel"
      aria-labelledby="tab-forensic"
      className="space-y-4"
    >
      {/* Section 1: 2-Stage Critic Audit Inspector */}
      <div className="rounded border border-borderSubtle bg-surface p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderSubtle pb-3">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-bull" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-inkPrimary">
              Nhật ký Kiểm toán 2-Stage Critic (Chống Ảo giác Số liệu)
            </h2>
          </div>
          <span className="rounded border border-bull/35 bg-bull/10 px-2 py-0.5 font-mono text-[11px] text-bull">
            Stage 1: &lt;20ms · $0 Python AST · Stage 2: temp=0.0 Fail-Closed
          </span>
        </div>

        <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-3">
          <div className="rounded border border-borderSubtle bg-canvas/70 p-3 text-xs">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-inkMuted">
              Trạng thái phiên kiểm toán gần nhất
            </div>
            <div className="mt-1.5 flex items-center gap-2 font-mono text-sm font-bold text-inkPrimary">
              {latestCriticAudit ? (
                latestCriticAudit.critic_passed ? (
                  <>
                    <CheckCircle2 className="h-4 w-4 text-bull" />
                    <span className="text-bull">PASSED</span>
                  </>
                ) : (
                  <>
                    <AlertTriangle className="h-4 w-4 text-warn" />
                    <span className="text-warn">SELF-CORRECTION</span>
                  </>
                )
              ) : (
                <>
                  <CheckCircle2 className="h-4 w-4 text-bull" />
                  <span className="text-bull">READY · 4/4 ADVERSARIAL GUARDS</span>
                </>
              )}
            </div>
            <p className="mt-1 text-[11px] text-inkSecondary">
              {latestCriticAudit
                ? `Job ${latestCriticAudit.job_id.slice(0, 8)} · Retry ${latestCriticAudit.retry_count}/2 · Stage 1 chặn ${latestCriticAudit.stage1_errors_caught} lỗi.`
                : "Chạy thẩm định SSE ở Tab 2 để xem log kiểm toán live, hoặc đối chiếu 4 chốt chặn cố định bên cạnh."}
            </p>
          </div>

          <div className="rounded border border-borderSubtle bg-canvas/70 p-3 text-xs">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-inkMuted">
              Stage 1 — Deterministic Python Verifier
            </div>
            <ul className="mt-1.5 space-y-1 text-[11px] text-inkSecondary">
              <li>• Sai số tỷ số VAS vượt ngưỡng &gt; 0.01% (tỷ VND / % / bps)</li>
              <li>• Vi phạm bất đẳng thức TA: `0 &lt; SL &lt; Entry &lt; TP1 &lt; TP2`</li>
              <li>• Thẻ `[CITE:chunk_id]` không tồn tại trong kho đã truy xuất</li>
            </ul>
          </div>

          <div className="rounded border border-borderSubtle bg-canvas/70 p-3 text-xs">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-inkMuted">
              Stage 2 — Semantic LLM Critic (Short-Circuit)
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-inkSecondary">
              Chỉ gọi LLM khi Stage 1 đạt chuẩn, kiểm tra mâu thuẫn logic FA × TA,
              tuân thủ chuẩn Ngân hàng TT49 vs Doanh nghiệp TT200, và tự động gắn
              cảnh báo nếu vượt quá 2 lần Self-Correction.
            </p>
          </div>
        </div>
      </div>

      {/* Section 2: Forensic YoY BCTC Footnote Diff */}
      <div className="rounded border border-borderSubtle bg-surface">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderSubtle px-4 py-3">
          <div className="flex items-center gap-2">
            <GitCompare className="h-4 w-4 text-brand" aria-hidden="true" />
            <div>
              <h2 className="text-sm font-semibold text-inkPrimary">
                Forensic YoY BCTC Diff — {ticker} (FY2024 vs FY2025)
              </h2>
              <p className="text-[11px] text-inkMuted">
                Đối chiếu ngữ nghĩa thuyết minh giữa 2 kỳ kiểm toán phát hiện rủi
                ro ẩn mới phát sinh &amp; dịch chuyển giọng văn ban lãnh đạo
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            {(
              [
                ["ALL", "Tất cả"],
                ["NEW_RISK_ADDED", "Rủi ro mới"],
                ["TONE_SHIFT", "Đổi giọng văn"],
                ["RISK_REMOVED", "Đã gỡ bỏ"],
              ] as const
            ).map(([val, label]) => (
              <button
                key={val}
                type="button"
                aria-pressed={diffFilter === val}
                onClick={() => setDiffFilter(val)}
                className={`rounded border px-2 py-1 font-medium transition-colors ${
                  diffFilter === val
                    ? "border-brand bg-brand/15 text-inkPrimary"
                    : "border-borderSubtle bg-canvas text-inkMuted hover:text-inkPrimary"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-3 p-4">
          {isYoyLoading ? (
            <div className="h-44 animate-pulse rounded bg-elevated" />
          ) : filteredDiffs.length === 0 ? (
            <p className="py-8 text-center text-xs text-inkMuted">
              Không ghi nhận thay đổi thuyết minh nào thuộc bộ lọc hiện tại cho{" "}
              {ticker}.
            </p>
          ) : (
            filteredDiffs.map((item, idx) => {
              const meta = changeTypeMeta(item.change_type);
              return (
                <article
                  key={`${item.section_title}-${idx}`}
                  className="rounded border border-borderSubtle bg-canvas/70 p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-xs font-semibold text-inkPrimary">
                      {item.section_title}
                    </h3>
                    <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px]">
                      <span
                        className={`rounded border px-1.5 py-0.5 font-semibold ${meta.badgeClass}`}
                      >
                        {meta.labelVi}
                      </span>
                      <span className="rounded border border-borderStrong bg-elevated px-1.5 py-0.5 text-inkSecondary">
                        Mức độ: {item.severity}
                      </span>
                      <span className="text-inkMuted">
                        Cosine: {(item.similarity_score * 100).toFixed(0)}%
                      </span>
                    </div>
                  </div>

                  <div className="mt-2.5 grid grid-cols-1 gap-2.5 md:grid-cols-2">
                    <div className="rounded border border-borderSubtle bg-surface/80 p-2.5">
                      <div className="mb-1 font-mono text-[10px] font-semibold uppercase text-inkMuted">
                        FY2024 {item.base_page ? `· Trang ${item.base_page}` : "· Không có"}
                      </div>
                      {item.old_text ? (
                        <SafeMarkdown content={item.old_text} />
                      ) : (
                        <p className="text-xs leading-relaxed text-inkMuted">
                          Khoản mục chưa xuất hiện trong BCTC FY2024.
                        </p>
                      )}
                    </div>
                    <div className="rounded border border-brand/25 bg-surface/80 p-2.5">
                      <div className="mb-1 font-mono text-[10px] font-semibold uppercase text-brand">
                        FY2025 {item.compare_page ? `· Trang ${item.compare_page}` : "· Đã gỡ"}
                      </div>
                      {item.new_text ? (
                        <SafeMarkdown content={item.new_text} />
                      ) : (
                        <p className="text-xs leading-relaxed text-inkMuted">
                          Khoản mục không còn xuất hiện trong BCTC FY2025.
                        </p>
                      )}
                    </div>
                  </div>

                  <div className="mt-2.5 rounded border-l-2 border-brand bg-brand/5 px-3 py-1.5 text-xs text-inkSecondary">
                    <span className="font-semibold text-inkPrimary">
                      Hàm ý đầu tư:{" "}
                    </span>
                    {item.investment_implication}
                  </div>
                </article>
              );
            })
          )}
        </div>
      </div>

      {/* Section 3: Deterministic ICB Peer Comparison Matrix */}
      <div className="rounded border border-borderSubtle bg-surface">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderSubtle px-4 py-3">
          <div className="flex items-center gap-2">
            <Scale className="h-4 w-4 text-brand" aria-hidden="true" />
            <div>
              <h2 className="text-sm font-semibold text-inkPrimary">
                Ma trận So sánh Đối thủ cùng Ngành ICB (100% Python VAS)
              </h2>
              <p className="text-[11px] text-inkMuted">
                Tự động xác định Leader/Laggard, Trung vị ngành &amp; Chốt chặn
                tách biệt Ngân hàng (TT49) với Phi tài chính (TT200)
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {PEER_PRESETS.map((preset) => {
              const active =
                preset.tickers.join(",") === peerTickers.join(",");
              return (
                <button
                  key={preset.label}
                  type="button"
                  aria-pressed={active}
                  onClick={() => {
                    setPeerTickers(preset.tickers);
                    setCustomPeerInput(preset.tickers.join(", "));
                  }}
                  className={`rounded border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                    active
                      ? "border-brand bg-brand/15 text-inkPrimary"
                      : "border-borderSubtle bg-canvas text-inkSecondary hover:text-inkPrimary"
                  }`}
                >
                  {preset.label}
                </button>
              );
            })}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const parsed = customPeerInput
                  .split(/[,\s]+/)
                  .map((t) => t.trim().toUpperCase())
                  .filter((t) => /^[A-Z0-9]{2,10}$/.test(t));
                const unique = Array.from(new Set(parsed)).slice(0, 5);
                if (unique.length >= 2) {
                  setPeerTickers(unique);
                }
              }}
              className="flex items-center gap-1"
            >
              <input
                type="text"
                value={customPeerInput}
                onChange={(e) => setCustomPeerInput(e.target.value.toUpperCase())}
                placeholder="VD: FPT, CMG, MWG"
                aria-label="Nhập 2 đến 5 mã cổ phiếu cần so sánh (cách nhau bằng dấu phẩy)"
                className="w-36 rounded border border-borderSubtle bg-canvas px-2 py-1 font-mono text-[11px] text-inkPrimary placeholder:text-inkMuted focus:border-brand focus:outline-none"
              />
              <button
                type="submit"
                className="rounded bg-brand px-2.5 py-1 text-[11px] font-semibold text-canvas hover:opacity-90"
              >
                So sánh
              </button>
            </form>
          </div>
        </div>

        <div className="p-4">
          {isPeerLoading || !peerReport ? (
            <div className="h-48 animate-pulse rounded bg-elevated" />
          ) : !peerReport.is_valid_comparison ? (
            <div
              role="alert"
              className="flex items-start gap-3 rounded border border-warn/50 bg-warn/10 p-4 text-xs"
            >
              <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-warn" />
              <div>
                <h3 className="font-semibold text-warn">
                  Chốt chặn Chuẩn Kế toán VAS đã kích hoạt (Comparison Blocked)
                </h3>
                <p className="mt-1 leading-relaxed text-inkPrimary">
                  {peerReport.blocked_reason}
                </p>
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="overflow-x-auto rounded border border-borderSubtle">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-borderSubtle bg-elevated/70 text-[11px] font-semibold uppercase tracking-wide text-inkMuted">
                      <th className="px-3.5 py-2.5">Chỉ số VAS FY{peerReport.fiscal_year}</th>
                      {peerReport.peers.map((p) => (
                        <th key={p.ticker} className="px-3 py-2.5 text-right font-mono">
                          {p.ticker}
                        </th>
                      ))}
                      <th className="px-3 py-2.5 text-right">Trung vị</th>
                      <th className="px-3.5 py-2.5 text-right">Dẫn đầu</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-borderSubtle/70">
                    {peerReport.metrics.map((row) => (
                      <tr key={row.metric} className="hover:bg-elevated/35">
                        <td className="px-3.5 py-2 font-medium text-inkPrimary">
                          {row.label_vi}
                        </td>
                        {peerReport.peers.map((p) => {
                          const val = row.values[p.ticker];
                          const isLeader = row.leader_ticker === p.ticker;
                          return (
                            <td
                              key={p.ticker}
                              className={`px-3 py-2 text-right font-mono tabular-nums ${
                                isLeader
                                  ? "font-semibold text-bull"
                                  : "text-inkSecondary"
                              }`}
                            >
                              {formatPeerCell(row, val)}
                            </td>
                          );
                        })}
                        <td className="px-3 py-2 text-right font-mono tabular-nums text-inkMuted">
                          {formatPeerCell(row, row.peer_median)}
                        </td>
                        <td className="px-3.5 py-2 text-right">
                          {row.leader_ticker ? (
                            <span className="inline-flex items-center gap-1 rounded border border-bull/35 bg-bull/10 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-bull">
                              <Award className="h-3 w-3" aria-hidden="true" />
                              {row.leader_ticker}
                            </span>
                          ) : (
                            "—"
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {peerReport.quantitative_highlights.length > 0 && (
                <ul className="space-y-1 rounded border border-borderSubtle bg-canvas/60 px-4 py-3 text-xs text-inkSecondary">
                  {peerReport.quantitative_highlights.map((hl, idx) => (
                    <li key={idx}>• {hl}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
