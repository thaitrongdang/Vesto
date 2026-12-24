"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  CandlestickSeries,
  ColorType,
  HistogramSeries,
  LineSeries,
  LineStyle,
  createChart,
  createSeriesMarkers,
  type SeriesMarker,
  type Time,
} from "lightweight-charts";
import { AlertCircle, Layers, ShieldCheck } from "lucide-react";
import {
  formatPriceVnd,
  formatVSASignalLabel,
  formatWeinsteinStage,
} from "@/lib/format";
import type {
  ChartCandlePoint,
  ChartPayloadResponse,
  TimeframeParam,
} from "@/lib/types";

interface IchimokuChartProps {
  chartData: ChartPayloadResponse | null;
  timeframe: TimeframeParam;
  onTimeframeChange: (tf: TimeframeParam) => void;
  isLoading: boolean;
}

function computeRsi14(
  candles: ChartCandlePoint[]
): { time: Time; value: number }[] {
  if (candles.length < 16) return [];
  const out: { time: Time; value: number }[] = [];
  let avgGain = 0;
  let avgLoss = 0;

  for (let i = 1; i <= 14; i++) {
    const diff = (candles[i]?.close ?? 0) - (candles[i - 1]?.close ?? 0);
    if (diff >= 0) avgGain += diff;
    else avgLoss -= diff;
  }
  avgGain /= 14;
  avgLoss /= 14;

  const toRsi = (g: number, l: number) =>
    l === 0 ? 100 : Number((100 - 100 / (1 + g / l)).toFixed(2));

  out.push({ time: candles[14]!.time as Time, value: toRsi(avgGain, avgLoss) });

  for (let i = 15; i < candles.length; i++) {
    const diff = (candles[i]?.close ?? 0) - (candles[i - 1]?.close ?? 0);
    const gain = diff > 0 ? diff : 0;
    const loss = diff < 0 ? -diff : 0;
    avgGain = (avgGain * 13 + gain) / 14;
    avgLoss = (avgLoss * 13 + loss) / 14;
    out.push({ time: candles[i]!.time as Time, value: toRsi(avgGain, avgLoss) });
  }
  return out;
}

export function IchimokuChart({
  chartData,
  timeframe,
  onTimeframeChange,
  isLoading,
}: IchimokuChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [showIchimoku, setShowIchimoku] = useState(true);
  const [showVsa, setShowVsa] = useState(true);
  const [showAtr, setShowAtr] = useState(true);
  const [showRsi, setShowRsi] = useState(true);

  const rsiData = useMemo(
    () => (chartData ? computeRsi14(chartData.candles) : []),
    [chartData]
  );

  useEffect(() => {
    const el = containerRef.current;
    if (!el || !chartData || chartData.candles.length === 0) return;

    const chart = createChart(el, {
      width: el.clientWidth,
      height: showRsi ? 470 : 390,
      layout: {
        background: { type: ColorType.Solid, color: "#080c14" },
        textColor: "#94a3b8",
        fontFamily: "var(--font-mono), ui-monospace, monospace",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: "#151f30" },
        horzLines: { color: "#151f30" },
      },
      crosshair: {
        vertLine: { color: "#334155", labelBackgroundColor: "#1e293b" },
        horzLine: { color: "#334155", labelBackgroundColor: "#1e293b" },
      },
      rightPriceScale: {
        borderColor: "#1e293b",
      },
      timeScale: {
        borderColor: "#1e293b",
        timeVisible: false,
      },
    });

    // Pane 0: Japanese Candlesticks
    const candleSeries = chart.addSeries(
      CandlestickSeries,
      {
        upColor: "#10b981",
        downColor: "#ef4444",
        borderUpColor: "#10b981",
        borderDownColor: "#ef4444",
        wickUpColor: "#10b981",
        wickDownColor: "#ef4444",
      },
      0
    );

    const candlePoints = chartData.candles.map((c) => ({
      time: c.time as Time,
      open: c.open,
      high: c.high,
      low: c.low,
      close: c.close,
    }));
    candleSeries.setData(candlePoints);

    // Pane 0 Overlay: Ichimoku Kinko Hyo (9/26/52) on 1D
    if (showIchimoku && timeframe === "1D" && chartData.ichimoku.series.length > 0) {
      const series = chartData.ichimoku.series;
      const addLine = (
        color: string,
        lineWidth: 1 | 2,
        lineStyle: LineStyle,
        points: { time: Time; value: number }[]
      ) => {
        if (points.length === 0) return;
        const ls = chart.addSeries(
          LineSeries,
          {
            color,
            lineWidth,
            lineStyle,
            priceLineVisible: false,
            lastValueVisible: false,
            crosshairMarkerVisible: false,
          },
          0
        );
        ls.setData(points);
      };

      const tenkan = series
        .filter((p) => p.tenkan_sen !== null)
        .map((p) => ({ time: p.trade_date as Time, value: p.tenkan_sen! }));
      const kijun = series
        .filter((p) => p.kijun_sen !== null)
        .map((p) => ({ time: p.trade_date as Time, value: p.kijun_sen! }));
      const spanA = series
        .filter((p) => p.senkou_span_a !== null)
        .map((p) => ({ time: p.trade_date as Time, value: p.senkou_span_a! }));
      const spanB = series
        .filter((p) => p.senkou_span_b !== null)
        .map((p) => ({ time: p.trade_date as Time, value: p.senkou_span_b! }));

      addLine("#0ea5e9", 1, LineStyle.Solid, tenkan);
      addLine("#f59e0b", 2, LineStyle.Solid, kijun);
      addLine("rgba(16, 185, 129, 0.72)", 1, LineStyle.Dashed, spanA);
      addLine("rgba(239, 68, 68, 0.72)", 1, LineStyle.Dashed, spanB);
    }

    // Pane 0 Overlay: VSA & Confirmed Pivot Markers
    if (showVsa) {
      const candleTimes = chartData.candles.map((c) => c.time);
      const matchCandleTime = (targetDate: string): string | null => {
        if (candleTimes.includes(targetDate)) return targetDate;
        const found = candleTimes.find((t) => t >= targetDate);
        return found ?? null;
      };

      const markersByTime = new Map<string, SeriesMarker<Time>>();
      for (const sig of chartData.vsa_markers) {
        const matched = matchCandleTime(sig.trade_date);
        if (!matched) continue;
        const meta = formatVSASignalLabel(sig.signal_type);
        markersByTime.set(matched, {
          time: matched as Time,
          position: meta.bullish ? "belowBar" : "aboveBar",
          color: meta.bullish ? "#10b981" : "#ef4444",
          shape: meta.bullish ? "arrowUp" : "arrowDown",
          text: meta.short,
        });
      }

      // Deduplicate & space confirmed Pivots so labels never collide ("Piv HPiv H")
      let lastPivotBarIdx = -999;
      for (const piv of chartData.cycle.pivots.slice(-6)) {
        const matched = matchCandleTime(piv.trade_date);
        if (!matched || markersByTime.has(matched)) continue;
        const barIdx = candleTimes.indexOf(matched);
        if (barIdx - lastPivotBarIdx < 8 || barIdx >= candleTimes.length - 4) {
          continue;
        }
        lastPivotBarIdx = barIdx;
        markersByTime.set(matched, {
          time: matched as Time,
          position: piv.kind === "LOW" ? "belowBar" : "aboveBar",
          color: piv.kind === "LOW" ? "#0ea5e9" : "#f59e0b",
          shape: "circle",
          text: piv.kind === "LOW" ? "Piv L" : "Piv H",
        });
      }

      const markers = Array.from(markersByTime.values()).sort((a, b) =>
        String(a.time).localeCompare(String(b.time))
      );
      createSeriesMarkers(candleSeries, markers);
    }

    // Pane 0 Overlay: Deterministic ATR Trade Setup Price Lines
    if (showAtr && chartData.trade_setup) {
      const s = chartData.trade_setup;
      candleSeries.createPriceLine({
        price: s.target_2,
        color: "#10b981",
        lineWidth: 1,
        lineStyle: LineStyle.Dotted,
        axisLabelVisible: true,
        title: `TP2 ${formatPriceVnd(s.target_2)}`,
      });
      candleSeries.createPriceLine({
        price: s.target_1,
        color: "#10b981",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: `TP1 ${formatPriceVnd(s.target_1)}`,
      });
      candleSeries.createPriceLine({
        price: s.entry_mid,
        color: "#0ea5e9",
        lineWidth: 1,
        lineStyle: LineStyle.Solid,
        axisLabelVisible: true,
        title: `Entry ${formatPriceVnd(s.entry_low)}–${formatPriceVnd(s.entry_high)}`,
      });
      candleSeries.createPriceLine({
        price: s.stop_loss,
        color: "#ef4444",
        lineWidth: 2,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: `SL ${formatPriceVnd(s.stop_loss)}`,
      });
    }

    // Pane 1: Dedicated Volume Histogram
    const volumeSeries = chart.addSeries(
      HistogramSeries,
      {
        priceFormat: { type: "volume" },
        priceLineVisible: false,
      },
      1
    );
    volumeSeries.setData(
      chartData.candles.map((c) => ({
        time: c.time as Time,
        value: c.volume,
        color:
          c.close >= c.open
            ? "rgba(16, 185, 129, 0.45)"
            : "rgba(239, 68, 68, 0.45)",
      }))
    );

    // Pane 2: Optional RSI(14)
    if (showRsi && rsiData.length > 0) {
      const rsiSeries = chart.addSeries(
        LineSeries,
        {
          color: "#38bdf8",
          lineWidth: 2,
          priceLineVisible: false,
        },
        2
      );
      rsiSeries.setData(rsiData);
      rsiSeries.createPriceLine({
        price: 70,
        color: "rgba(239, 68, 68, 0.45)",
        lineWidth: 1,
        lineStyle: LineStyle.Dotted,
        axisLabelVisible: false,
        title: "70",
      });
      rsiSeries.createPriceLine({
        price: 30,
        color: "rgba(16, 185, 129, 0.45)",
        lineWidth: 1,
        lineStyle: LineStyle.Dotted,
        axisLabelVisible: false,
        title: "30",
      });
    }

    const panes = chart.panes();
    panes[0]?.setStretchFactor(showRsi ? 0.58 : 0.74);
    panes[1]?.setStretchFactor(showRsi ? 0.2 : 0.26);
    if (showRsi) {
      panes[2]?.setStretchFactor(0.22);
    }

    chart.timeScale().fitContent();

    const resizeObserver = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width;
      if (width && width > 0) {
        chart.applyOptions({ width: Math.floor(width) });
      }
    });
    resizeObserver.observe(el);

    return () => {
      resizeObserver.disconnect();
      chart.remove();
    };
  }, [chartData, timeframe, showIchimoku, showVsa, showAtr, showRsi, rsiData]);

  if (isLoading || !chartData) {
    return (
      <div
        role="status"
        aria-busy="true"
        aria-label="Đang tải biểu đồ kỹ thuật"
        className="h-[520px] animate-pulse rounded border border-borderSubtle bg-surface"
      />
    );
  }

  const setup = chartData.trade_setup;

  return (
    <div className="rounded border border-borderSubtle bg-surface">
      {/* Chart Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderSubtle px-4 py-2.5">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-brand" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-inkPrimary">
            Biểu đồ Kỹ thuật {chartData.ticker} · Lightweight Charts v5
          </h2>
          <span className="hidden rounded border border-borderSubtle bg-canvas px-1.5 py-0.5 font-mono text-[10px] text-inkMuted sm:inline">
            As of {chartData.as_of_date}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {/* Timeframe Switcher */}
          <div
            className="inline-flex rounded border border-borderSubtle bg-canvas p-0.5"
            role="group"
            aria-label="Khung thời gian"
          >
            {(["1D", "1W"] as const).map((tf) => (
              <button
                key={tf}
                type="button"
                aria-pressed={timeframe === tf}
                onClick={() => onTimeframeChange(tf)}
                className={`rounded px-2 py-0.5 font-mono text-[11px] font-semibold transition-colors ${
                  timeframe === tf
                    ? "bg-brand text-canvas"
                    : "text-inkSecondary hover:text-inkPrimary"
                }`}
              >
                {tf}
              </button>
            ))}
          </div>

          {/* Layer Toggles */}
          {[
            {
              label: timeframe === "1W" ? "Ichimoku (1D)" : "Ichimoku",
              active: showIchimoku && timeframe === "1D",
              disabled: timeframe === "1W",
              title:
                timeframe === "1W"
                  ? "Mây Ichimoku (9/26/52) áp dụng trên khung Ngày (1D)"
                  : "Bật/tắt Mây Ichimoku (9/26/52)",
              toggle: () => setShowIchimoku((v) => !v),
            },
            {
              label: "VSA & Pivots",
              active: showVsa,
              disabled: false,
              title: "Bật/tắt tín hiệu VSA & Pivot đã xác nhận",
              toggle: () => setShowVsa((v) => !v),
            },
            {
              label: "Vùng ATR",
              active: showAtr,
              disabled: false,
              title: "Bật/tắt vùng Entry / Stop-Loss / TP1 / TP2 theo ATR(14)",
              toggle: () => setShowAtr((v) => !v),
            },
            {
              label: "RSI(14)",
              active: showRsi,
              disabled: false,
              title: "Bật/tắt khung chỉ báo RSI(14)",
              toggle: () => setShowRsi((v) => !v),
            },
          ].map((btn) => (
            <button
              key={btn.label}
              type="button"
              disabled={btn.disabled}
              title={btn.title}
              aria-pressed={btn.active}
              onClick={btn.toggle}
              className={`rounded border px-2 py-1 text-[11px] font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-brand disabled:cursor-not-allowed disabled:opacity-45 ${
                btn.active
                  ? "border-brand/50 bg-brand/15 text-inkPrimary"
                  : "border-borderSubtle bg-canvas text-inkMuted hover:text-inkSecondary"
              }`}
            >
              {btn.label}
            </button>
          ))}
        </div>
      </div>

      {/* Lightweight Charts v5 Canvas */}
      <div className="relative p-2">
        <div
          ref={containerRef}
          className="w-full overflow-hidden rounded border border-borderSubtle/70"
        />
      </div>

      {/* Deterministic Polars TA Summary Strip */}
      <div className="grid grid-cols-2 gap-2 border-t border-borderSubtle bg-canvas/50 px-4 py-3 text-xs sm:grid-cols-3 lg:grid-cols-6">
        <div>
          <div className="text-[10px] uppercase tracking-wider text-inkMuted">
            Chu kỳ Tuần (Weinstein)
          </div>
          <div className="mt-0.5 font-medium text-inkPrimary">
            {formatWeinsteinStage(chartData.cycle.weekly_stage)}
          </div>
        </div>
        <div>
          <div className="text-[10px] uppercase tracking-wider text-inkMuted">
            Vị thế Mây Kumo
          </div>
          <div className="mt-0.5 font-mono text-inkPrimary">
            {chartData.ichimoku.price_vs_kumo} ·{" "}
            <span
              className={
                chartData.ichimoku.current_kumo_color === "BULLISH_GREEN"
                  ? "text-bull"
                  : "text-bear"
              }
            >
              {chartData.ichimoku.current_kumo_color === "BULLISH_GREEN"
                ? "Mây Xanh"
                : "Mây Đỏ"}
            </span>
          </div>
        </div>
        <div>
          <div className="text-[10px] uppercase tracking-wider text-inkMuted">
            Vùng Entry tham chiếu
          </div>
          <div className="mt-0.5 font-mono font-semibold text-brand tabular-nums">
            {formatPriceVnd(setup.entry_low)} – {formatPriceVnd(setup.entry_high)}
          </div>
        </div>
        <div>
          <div className="text-[10px] uppercase tracking-wider text-inkMuted">
            Stop-Loss (ATR {formatPriceVnd(setup.atr_14)})
          </div>
          <div className="mt-0.5 font-mono font-semibold text-bear tabular-nums">
            {formatPriceVnd(setup.stop_loss)}
          </div>
        </div>
        <div>
          <div className="text-[10px] uppercase tracking-wider text-inkMuted">
            Mục tiêu TP1 / TP2
          </div>
          <div className="mt-0.5 font-mono font-semibold text-bull tabular-nums">
            {formatPriceVnd(setup.target_1)} / {formatPriceVnd(setup.target_2)}
          </div>
        </div>
        <div>
          <div className="text-[10px] uppercase tracking-wider text-inkMuted">
            Tỷ lệ Risk : Reward
          </div>
          <div className="mt-0.5 flex items-center gap-1 font-mono font-semibold tabular-nums text-inkPrimary">
            <ShieldCheck
              className={`h-3.5 w-3.5 ${
                setup.is_valid_risk_reward ? "text-bull" : "text-warn"
              }`}
              aria-hidden="true"
            />
            <span>1 : {setup.risk_reward_ratio.toFixed(2)}</span>
          </div>
        </div>
      </div>

      {/* Mandatory Legal Financial Disclaimer */}
      <div className="flex items-start gap-2 border-t border-borderSubtle bg-warn/5 px-4 py-2 text-[11px] text-inkSecondary">
        <AlertCircle
          className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warn"
          aria-hidden="true"
        />
        <span>{chartData.disclaimer}</span>
      </div>
    </div>
  );
}
