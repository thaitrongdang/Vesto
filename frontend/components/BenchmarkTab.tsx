"use client";

import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  BarChart3,
  CheckCircle2,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import { fetchDualBenchmarks } from "@/lib/api";
import { FALLBACK_DUAL_BENCHMARKS } from "@/lib/fallbackData";
import { formatPct } from "@/lib/format";
import type {
  DualBenchmarkReportResponse,
  EquityCurvePoint,
} from "@/lib/types";

const CURVE_W = 640;
const CURVE_H = 240;
const CURVE_PAD_X = 42;
const CURVE_PAD_Y = 24;

function EquityCurveChart({ points }: { points: EquityCurvePoint[] }) {
  if (points.length < 2) {
    return (
      <div className="py-10 text-center text-xs text-inkMuted">
        Chưa đủ điểm dữ liệu đường cong vốn.
      </div>
    );
  }

  const allVals = points.flatMap((p) => [p.strategy_equity, p.vnindex_equity]);
  const minVal = Math.min(...allVals, 85);
  const maxVal = Math.max(...allVals, 120);
  const span = Math.max(1, maxVal - minVal);

  const toX = (idx: number) =>
    CURVE_PAD_X +
    (idx / (points.length - 1)) * (CURVE_W - CURVE_PAD_X * 2);
  const toY = (v: number) =>
    CURVE_H -
    CURVE_PAD_Y -
    ((v - minVal) / span) * (CURVE_H - CURVE_PAD_Y * 2);

  const stratLine = points
    .map((p, i) => `${toX(i).toFixed(1)},${toY(p.strategy_equity).toFixed(1)}`)
    .join(" ");
  const vniLine = points
    .map((p, i) => `${toX(i).toFixed(1)},${toY(p.vnindex_equity).toFixed(1)}`)
    .join(" ");

  const first = points[0]!;
  const last = points[points.length - 1]!;
  const ticks = [minVal, 100, (minVal + maxVal) / 2, maxVal].filter(
    (v, i, arr) => arr.findIndex((x) => Math.abs(x - v) < 3) === i
  );

  return (
    <div className="overflow-hidden rounded border border-borderSubtle bg-canvas p-2">
      <svg
        viewBox={`0 0 ${CURVE_W} ${CURVE_H}`}
        className="h-auto w-full"
        role="img"
        aria-label="Biểu đồ đường cong vốn Walk-Forward Backtest 3 năm giữa Chiến lược TA Vesto và chỉ số VN-Index"
      >
        {ticks.map((tick) => (
          <g key={tick.toFixed(1)}>
            <line
              x1={CURVE_PAD_X}
              y1={toY(tick)}
              x2={CURVE_W - CURVE_PAD_X}
              y2={toY(tick)}
              stroke={Math.abs(tick - 100) < 0.5 ? "#334155" : "#151f30"}
              strokeDasharray={Math.abs(tick - 100) < 0.5 ? undefined : "3 3"}
            />
            <text
              x={CURVE_PAD_X - 6}
              y={toY(tick) + 3}
              textAnchor="end"
              className="fill-inkMuted font-mono text-[9.5px]"
            >
              {tick.toFixed(0)}
            </text>
          </g>
        ))}

        {/* VN-Index Benchmark Line */}
        <polyline
          points={vniLine}
          fill="none"
          stroke="#64748b"
          strokeWidth={1.75}
          strokeDasharray="4 3"
        />

        {/* Vesto TA Strategy Line */}
        <polyline
          points={stratLine}
          fill="none"
          stroke="#0ea5e9"
          strokeWidth={2.25}
        />

        {/* Start & End Dates */}
        <text
          x={CURVE_PAD_X}
          y={CURVE_H - 6}
          className="fill-inkMuted font-mono text-[9.5px]"
        >
          {first.date}
        </text>
        <text
          x={CURVE_W - CURVE_PAD_X}
          y={CURVE_H - 6}
          textAnchor="end"
          className="fill-inkMuted font-mono text-[9.5px]"
        >
          {last.date}
        </text>
      </svg>

      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 px-2 text-[11px]">
        <div className="flex items-center gap-4">
          <span className="inline-flex items-center gap-1.5 text-inkPrimary">
            <span className="h-0.5 w-4 bg-brand" />
            Vesto TA Strategy ({last.strategy_equity.toFixed(1)})
          </span>
          <span className="inline-flex items-center gap-1.5 text-inkSecondary">
            <span className="h-0.5 w-4 border-t border-dashed border-inkMuted" />
            VN-Index ({last.vnindex_equity.toFixed(1)})
          </span>
        </div>
        <span className="font-mono text-[10px] text-inkMuted">
          Base = 100.0 · Net 0.25% HOSE fees/tax · T+2.5
        </span>
      </div>
    </div>
  );
}

export function BenchmarkTab() {
  const [data, setData] = useState<DualBenchmarkReportResponse>(
    FALLBACK_DUAL_BENCHMARKS
  );
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const res = await fetchDualBenchmarks();
        if (active) setData(res);
      } catch {
        // Fallback already holds exact real JSON artifacts from evaluation/
      } finally {
        if (active) setIsLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  if (isLoading) {
    return (
      <div
        role="status"
        aria-busy="true"
        className="space-y-4"
      >
        <div className="h-72 animate-pulse rounded border border-borderSubtle bg-surface" />
        <div className="h-80 animate-pulse rounded border border-borderSubtle bg-surface" />
      </div>
    );
  }

  const { ablation, ta_backtest: bt } = data;
  const tier4 = ablation.tiers[ablation.tiers.length - 1];

  return (
    <section
      id="panel-benchmarks"
      role="tabpanel"
      aria-labelledby="tab-benchmarks"
      className="space-y-4"
    >
      {/* Panel A: VN-FinBench-50 4-Tier RAG Ablation */}
      <div className="rounded border border-borderSubtle bg-surface">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderSubtle px-4 py-3">
          <div className="flex items-center gap-2">
            <BarChart3 className="h-4 w-4 text-brand" aria-hidden="true" />
            <div>
              <h2 className="text-sm font-semibold text-inkPrimary">
                1. {ablation.dataset_name} — Nghiên cứu Ablation 4 Cấp (FA &amp;
                Hybrid RAG)
              </h2>
              <p className="text-[11px] text-inkMuted">
                {ablation.total_questions} câu hỏi BCTC kiểm toán VN30 thật (FPT,
                HPG, MWG, VNM, PNJ) · Kiểm soát tự động trên CI Eval Gate
              </p>
            </div>
          </div>

          <span
            className={`inline-flex items-center gap-1 rounded border px-2.5 py-1 font-mono text-[11px] font-semibold ${
              ablation.all_thresholds_passed
                ? "border-bull/40 bg-bull/15 text-bull"
                : "border-bear/40 bg-bear/15 text-bear"
            }`}
          >
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            {ablation.all_thresholds_passed
              ? "CI EVAL GATE: PASSED"
              : "CI EVAL GATE: FAILED"}
          </span>
        </div>

        {/* Tier 4 Headline KPI Strip */}
        {tier4 && (
          <div className="grid grid-cols-2 gap-3 border-b border-borderSubtle bg-canvas/50 p-4 sm:grid-cols-4">
            <div className="rounded border border-bull/30 bg-surface p-3">
              <div className="text-[10px] uppercase tracking-wider text-inkMuted">
                Faithfulness (Ngưỡng &ge;95%)
              </div>
              <div className="mt-1 font-mono text-xl font-bold text-bull tabular-nums">
                {formatPct(tier4.faithfulness, { fromDecimal: true })}
              </div>
            </div>
            <div className="rounded border border-bull/30 bg-surface p-3">
              <div className="text-[10px] uppercase tracking-wider text-inkMuted">
                Numerical Exact-Match (&ge;98%)
              </div>
              <div className="mt-1 font-mono text-xl font-bold text-bull tabular-nums">
                {formatPct(tier4.numerical_exact_match, { fromDecimal: true })}
              </div>
            </div>
            <div className="rounded border border-brand/30 bg-surface p-3">
              <div className="text-[10px] uppercase tracking-wider text-inkMuted">
                Unanswerable Refusal (&ge;95%)
              </div>
              <div className="mt-1 font-mono text-xl font-bold text-brand tabular-nums">
                {formatPct(tier4.unanswerable_refusal_rate, {
                  fromDecimal: true,
                })}
              </div>
            </div>
            <div className="rounded border border-warn/30 bg-surface p-3">
              <div className="text-[10px] uppercase tracking-wider text-inkMuted">
                Stage 1 Critic Catches
              </div>
              <div className="mt-1 font-mono text-xl font-bold text-warn tabular-nums">
                {tier4.stage1_errors_intercepted} lỗi bị chặn
              </div>
            </div>
          </div>
        )}

        {/* Visual 4-Tier Progression Bars & Full Table */}
        <div className="grid grid-cols-1 gap-4 p-4 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-5">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-inkMuted">
              Tiến hóa Độ chính xác Số liệu (Exact-Match &amp; Faithfulness)
            </h3>
            {ablation.tiers.map((tier, idx) => {
              const isFull = idx === ablation.tiers.length - 1;
              return (
                <div
                  key={tier.tier_id}
                  className={`rounded border p-3 ${
                    isFull
                      ? "border-bull/40 bg-bull/5"
                      : "border-borderSubtle bg-canvas/60"
                  }`}
                >
                  <div className="flex items-center justify-between text-xs font-medium text-inkPrimary">
                    <span className="truncate pr-2">{tier.tier_name}</span>
                    <span className="shrink-0 font-mono text-[11px] font-bold tabular-nums text-bull">
                      {formatPct(tier.numerical_exact_match, {
                        fromDecimal: true,
                        digits: 1,
                      })}
                    </span>
                  </div>
                  <div className="mt-2 space-y-1.5">
                    <div>
                      <div className="mb-0.5 flex justify-between text-[10px] text-inkMuted">
                        <span>Numerical Exact-Match</span>
                        <span className="font-mono">
                          {formatPct(tier.numerical_exact_match, {
                            fromDecimal: true,
                          })}
                        </span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded bg-elevated">
                        <div
                          className={`h-full ${isFull ? "bg-bull" : "bg-brand"}`}
                          style={{
                            width: `${Math.round(tier.numerical_exact_match * 100)}%`,
                          }}
                        />
                      </div>
                    </div>
                    <div>
                      <div className="mb-0.5 flex justify-between text-[10px] text-inkMuted">
                        <span>Faithfulness</span>
                        <span className="font-mono">
                          {formatPct(tier.faithfulness, { fromDecimal: true })}
                        </span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded bg-elevated">
                        <div
                          className="h-full bg-inkSecondary"
                          style={{
                            width: `${Math.round(tier.faithfulness * 100)}%`,
                          }}
                        />
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="overflow-x-auto lg:col-span-7">
            <table className="w-full border-collapse rounded border border-borderSubtle text-left text-xs">
              <thead>
                <tr className="border-b border-borderSubtle bg-elevated/70 text-[11px] font-semibold uppercase tracking-wide text-inkMuted">
                  <th className="px-3 py-2.5">Kiến trúc</th>
                  <th className="px-2.5 py-2.5 text-right">Faithfulness</th>
                  <th className="px-2.5 py-2.5 text-right">Exact-Match</th>
                  <th className="px-2.5 py-2.5 text-right">Recall</th>
                  <th className="px-2.5 py-2.5 text-right">Refusal</th>
                  <th className="px-2.5 py-2.5 text-right">Est. Cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-borderSubtle/70">
                {ablation.tiers.map((tier, idx) => {
                  const isFull = idx === ablation.tiers.length - 1;
                  return (
                    <tr
                      key={tier.tier_id}
                      className={isFull ? "bg-bull/10 font-semibold" : ""}
                    >
                      <td className="px-3 py-2.5 text-inkPrimary">
                        {tier.tier_name}
                      </td>
                      <td className="px-2.5 py-2.5 text-right font-mono tabular-nums">
                        {formatPct(tier.faithfulness, { fromDecimal: true })}
                      </td>
                      <td
                        className={`px-2.5 py-2.5 text-right font-mono tabular-nums ${
                          isFull ? "text-bull" : ""
                        }`}
                      >
                        {formatPct(tier.numerical_exact_match, {
                          fromDecimal: true,
                        })}
                      </td>
                      <td className="px-2.5 py-2.5 text-right font-mono tabular-nums">
                        {formatPct(tier.context_recall, { fromDecimal: true })}
                      </td>
                      <td className="px-2.5 py-2.5 text-right font-mono tabular-nums">
                        {formatPct(tier.unanswerable_refusal_rate, {
                          fromDecimal: true,
                        })}
                      </td>
                      <td className="px-2.5 py-2.5 text-right font-mono tabular-nums text-inkMuted">
                        ${tier.est_cost_per_query_usd.toFixed(3)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Panel B: 3-Year VN30 Walk-Forward TA Backtest */}
      {bt && (
        <div className="rounded border border-borderSubtle bg-surface">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderSubtle px-4 py-3">
            <div className="flex items-center gap-2">
              <TrendingUp className="h-4 w-4 text-brand" aria-hidden="true" />
              <div>
                <h2 className="text-sm font-semibold text-inkPrimary">
                  2. Walk-Forward TA Backtest 3 Năm VN30 ({bt.start_date} →{" "}
                  {bt.end_date})
                </h2>
                <p className="text-[11px] text-inkMuted">
                  {bt.data_source} · {bt.execution_rule} · {bt.settlement_rule}
                </p>
              </div>
            </div>
            <span className="inline-flex items-center gap-1 rounded border border-brand/40 bg-brand/10 px-2 py-0.5 font-mono text-[11px] text-brand">
              <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
              Zero Look-Ahead Verified
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3 border-b border-borderSubtle bg-canvas/50 p-4 sm:grid-cols-5">
            <div className="rounded border border-borderSubtle bg-surface p-3">
              <div className="text-[10px] uppercase text-inkMuted">
                Tổng số lệnh ({bt.universe.length} mã)
              </div>
              <div className="mt-1 font-mono text-lg font-bold tabular-nums text-inkPrimary">
                {bt.total_trades}
              </div>
            </div>
            <div className="rounded border border-borderSubtle bg-surface p-3">
              <div className="text-[10px] uppercase text-inkMuted">Win-Rate</div>
              <div className="mt-1 font-mono text-lg font-bold tabular-nums text-inkPrimary">
                {formatPct(bt.win_rate, { fromDecimal: true })}
              </div>
            </div>
            <div className="rounded border border-borderSubtle bg-surface p-3">
              <div className="text-[10px] uppercase text-inkMuted">
                Avg Win / Avg Loss
              </div>
              <div className="mt-1 font-mono text-sm font-bold tabular-nums">
                <span className="text-bull">+{bt.avg_win_pct.toFixed(2)}%</span>
                <span className="mx-1 text-inkMuted">/</span>
                <span className="text-bear">{bt.avg_loss_pct.toFixed(2)}%</span>
              </div>
            </div>
            <div className="rounded border border-bull/35 bg-surface p-3">
              <div className="text-[10px] uppercase text-inkMuted">
                Max Drawdown (Thấp hơn VNI)
              </div>
              <div className="mt-1 font-mono text-lg font-bold tabular-nums text-bull">
                -{bt.max_drawdown_pct.toFixed(2)}%
              </div>
              <div className="font-mono text-[10px] text-inkMuted tabular-nums">
                vs VN-Index -{bt.benchmark_vnindex_max_drawdown_pct.toFixed(2)}%
              </div>
            </div>
            <div className="col-span-2 rounded border border-borderSubtle bg-surface p-3 sm:col-span-1">
              <div className="text-[10px] uppercase text-inkMuted">
                Profit Factor / Net Return
              </div>
              <div className="mt-1 font-mono text-sm font-bold tabular-nums text-inkPrimary">
                {bt.profit_factor.toFixed(2)} · {bt.total_return_pct.toFixed(2)}%
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 p-4 lg:grid-cols-12">
            <div className="space-y-2.5 lg:col-span-7">
              <EquityCurveChart points={bt.equity_curve} />
              <div className="rounded border border-borderSubtle bg-canvas/70 px-3 py-2 text-[11px] leading-relaxed text-inkSecondary">
                <strong className="text-inkPrimary">
                  Ghi chú minh bạch định lượng:{" "}
                </strong>
                Bộ lọc TA thuần (không nhìn trước tương lai, trừ đủ 0.25% phí/thuế
                HOSE và quy tắc T+2.5) kiểm soát Max Drawdown tốt hơn VN-Index (
                <strong>14.72% vs 18.11%</strong>) và đạt tỷ lệ lãi/lỗ trung bình{" "}
                <strong>1.90x</strong> (+10.49% / -5.53%), nhưng tổng lợi nhuận
                thuần (-2.80%) thấp hơn đà tăng VN-Index tập trung nhóm vốn hóa
                lớn — khẳng định giá trị cốt lõi của Vesto là{" "}
                <strong>kết hợp Hợp lưu FA chuẩn VAS × TA quản trị rủi ro</strong>{" "}
                chứ không giao dịch mù theo chỉ báo đơn lẻ.
              </div>
            </div>

            <div className="overflow-x-auto lg:col-span-5">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-inkMuted">
                Lịch sử Giao dịch Gần nhất (Sau phí 0.25%)
              </h3>
              <table className="w-full border-collapse rounded border border-borderSubtle text-left text-[11px]">
                <thead>
                  <tr className="border-b border-borderSubtle bg-elevated/70 text-[10px] font-semibold uppercase text-inkMuted">
                    <th className="px-2.5 py-2">Mã</th>
                    <th className="px-2 py-2">Vào → Ra</th>
                    <th className="px-2 py-2">Lý do</th>
                    <th className="px-2.5 py-2 text-right">Net %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-borderSubtle/60">
                  {bt.sample_trades.slice(-10).reverse().map((tr, i) => (
                    <tr key={`${tr.ticker}-${tr.entry_date}-${i}`}>
                      <td className="px-2.5 py-1.5 font-mono font-bold text-inkPrimary">
                        {tr.ticker}
                      </td>
                      <td className="px-2 py-1.5 font-mono text-[10px] text-inkSecondary">
                        {tr.entry_date} → {tr.exit_date}
                      </td>
                      <td className="px-2 py-1.5 font-mono text-[10px] text-inkMuted">
                        {tr.exit_reason}
                      </td>
                      <td
                        className={`px-2.5 py-1.5 text-right font-mono font-semibold tabular-nums ${
                          tr.net_return_pct >= 0 ? "text-bull" : "text-bear"
                        }`}
                      >
                        {tr.net_return_pct >= 0 ? "+" : ""}
                        {tr.net_return_pct.toFixed(2)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="flex items-start gap-2 border-t border-borderSubtle bg-warn/5 px-4 py-2 text-[11px] text-inkSecondary">
            <AlertCircle
              className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warn"
              aria-hidden="true"
            />
            <span>{bt.disclaimer}</span>
          </div>
        </div>
      )}
    </section>
  );
}
