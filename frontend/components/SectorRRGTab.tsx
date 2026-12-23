"use client";

import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Building2,
  Filter,
  Search,
  ShieldAlert,
  TrendingUp,
  X,
} from "lucide-react";
import {
  formatPct,
  formatRatio,
  getQuadrantMeta,
} from "@/lib/format";
import type {
  RRGTrailPoint,
  ScreenerItem,
  SectorRRGItem,
} from "@/lib/types";

interface SectorRRGTabProps {
  snapshotDate: string | null;
  sectors: SectorRRGItem[];
  screenerItems: ScreenerItem[];
  selectedSector: string | null;
  onSelectSector: (sector: string | null) => void;
  onAnalyzeTicker: (ticker: string) => void;
  isLoading: boolean;
}

const SVG_W = 540;
const SVG_H = 380;
const PAD = 38;
const MIN_X = 94;
const MAX_X = 106;
const MIN_Y = 94;
const MAX_Y = 106;

function mapX(val: number): number {
  const clamped = Math.max(MIN_X, Math.min(MAX_X, val));
  return PAD + ((clamped - MIN_X) / (MAX_X - MIN_X)) * (SVG_W - PAD * 2);
}

function mapY(val: number): number {
  const clamped = Math.max(MIN_Y, Math.min(MAX_Y, val));
  return SVG_H - PAD - ((clamped - MIN_Y) / (MAX_Y - MIN_Y)) * (SVG_H - PAD * 2);
}

function normalizeTrail(
  trail: RRGTrailPoint[],
  currentX: number,
  currentY: number
): [number, number][] {
  const pts: [number, number][] = [];
  for (const pt of trail) {
    if (Array.isArray(pt) && pt.length >= 2) {
      pts.push([Number(pt[0]), Number(pt[1])]);
    } else if (pt && typeof pt === "object" && "rs_ratio" in pt) {
      pts.push([Number(pt.rs_ratio), Number(pt.rs_momentum)]);
    }
  }
  const last = pts[pts.length - 1];
  if (
    !last ||
    Math.abs(last[0] - currentX) > 0.01 ||
    Math.abs(last[1] - currentY) > 0.01
  ) {
    pts.push([currentX, currentY]);
  }
  return pts;
}

export function SectorRRGTab({
  snapshotDate,
  sectors,
  screenerItems,
  selectedSector,
  onSelectSector,
  onAnalyzeTicker,
  isLoading,
}: SectorRRGTabProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [hoveredSector, setHoveredSector] = useState<string | null>(null);

  const filteredStocks = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return screenerItems.filter((item) => {
      if (selectedSector && item.icb_sector !== selectedSector) return false;
      if (!q) return true;
      return (
        item.ticker.toLowerCase().includes(q) ||
        item.name.toLowerCase().includes(q) ||
        item.icb_sector.toLowerCase().includes(q)
      );
    });
  }, [screenerItems, selectedSector, searchQuery]);

  const cx = mapX(100);
  const cy = mapY(100);

  if (isLoading) {
    return (
      <div
        role="status"
        aria-busy="true"
        aria-label="Đang tải dữ liệu Radar Ngành RRG"
        className="grid grid-cols-1 gap-4 lg:grid-cols-12"
      >
        <div className="h-[480px] animate-pulse rounded border border-borderSubtle bg-surface lg:col-span-5" />
        <div className="h-[480px] animate-pulse rounded border border-borderSubtle bg-surface lg:col-span-7" />
      </div>
    );
  }

  return (
    <section
      id="panel-rrg"
      role="tabpanel"
      aria-labelledby="tab-rrg"
      className="grid grid-cols-1 gap-4 lg:grid-cols-12"
    >
      {/* Left: Interactive JdK Relative Rotation Graph */}
      <div className="flex flex-col rounded border border-borderSubtle bg-surface lg:col-span-5">
        <div className="flex items-center justify-between border-b border-borderSubtle px-4 py-3">
          <div>
            <h2 className="text-sm font-semibold text-inkPrimary">
              Radar Sức mạnh Ngành ICB (JdK RRG vs VN-Index)
            </h2>
            <p className="mt-0.5 text-[11px] text-inkMuted">
              Đuôi 5 tuần · Bấm vào nhóm ngành để lọc cổ phiếu bên phải
            </p>
          </div>
          {snapshotDate && (
            <span className="rounded border border-borderSubtle bg-canvas px-2 py-0.5 font-mono text-[11px] text-inkSecondary">
              {snapshotDate}
            </span>
          )}
        </div>

        <div className="p-3">
          <div className="overflow-hidden rounded border border-borderSubtle bg-canvas">
            <svg
              viewBox={`0 0 ${SVG_W} ${SVG_H}`}
              className="h-auto w-full select-none"
              role="img"
              aria-label="Biểu đồ Relative Rotation Graph 4 góc phần tư so sánh sức mạnh các ngành ICB với VN-Index"
            >
              {/* Quadrant Tints */}
              <rect
                x={cx}
                y={PAD}
                width={SVG_W - PAD - cx}
                height={cy - PAD}
                fill="#10b981"
                fillOpacity={0.07}
              />
              <rect
                x={PAD}
                y={PAD}
                width={cx - PAD}
                height={cy - PAD}
                fill="#0ea5e9"
                fillOpacity={0.06}
              />
              <rect
                x={cx}
                y={cy}
                width={SVG_W - PAD - cx}
                height={SVG_H - PAD - cy}
                fill="#f59e0b"
                fillOpacity={0.06}
              />
              <rect
                x={PAD}
                y={cy}
                width={cx - PAD}
                height={SVG_H - PAD - cy}
                fill="#ef4444"
                fillOpacity={0.07}
              />

              {/* Subtle grid lines */}
              {[96, 98, 102, 104].map((tick) => (
                <g key={tick}>
                  <line
                    x1={mapX(tick)}
                    y1={PAD}
                    x2={mapX(tick)}
                    y2={SVG_H - PAD}
                    stroke="#1e293b"
                    strokeDasharray="3 3"
                  />
                  <line
                    x1={PAD}
                    y1={mapY(tick)}
                    x2={SVG_W - PAD}
                    y2={mapY(tick)}
                    stroke="#1e293b"
                    strokeDasharray="3 3"
                  />
                </g>
              ))}

              {/* Center Axes (100, 100) */}
              <line
                x1={cx}
                y1={PAD}
                x2={cx}
                y2={SVG_H - PAD}
                stroke="#475569"
                strokeWidth={1.25}
              />
              <line
                x1={PAD}
                y1={cy}
                x2={SVG_W - PAD}
                y2={cy}
                stroke="#475569"
                strokeWidth={1.25}
              />

              {/* Quadrant Corner Labels */}
              <text
                x={SVG_W - PAD - 6}
                y={PAD + 15}
                textAnchor="end"
                className="fill-bull text-[10px] font-semibold uppercase tracking-wider"
              >
                Dẫn dắt · Leading
              </text>
              <text
                x={PAD + 6}
                y={PAD + 15}
                textAnchor="start"
                className="fill-brand text-[10px] font-semibold uppercase tracking-wider"
              >
                Cải thiện · Improving
              </text>
              <text
                x={SVG_W - PAD - 6}
                y={SVG_H - PAD - 6}
                textAnchor="end"
                className="fill-warn text-[10px] font-semibold uppercase tracking-wider"
              >
                Suy yếu · Weakening
              </text>
              <text
                x={PAD + 6}
                y={SVG_H - PAD - 6}
                textAnchor="start"
                className="fill-bear text-[10px] font-semibold uppercase tracking-wider"
              >
                Tụt hậu · Lagging
              </text>

              {/* Axis titles */}
              <text
                x={SVG_W / 2}
                y={SVG_H - 10}
                textAnchor="middle"
                className="fill-inkMuted font-mono text-[10px]"
              >
                JdK RS-Ratio (Sức mạnh tương đối vs VN-Index = 100)
              </text>
              <text
                x={14}
                y={SVG_H / 2}
                textAnchor="middle"
                transform={`rotate(-90 14 ${SVG_H / 2})`}
                className="fill-inkMuted font-mono text-[10px]"
              >
                JdK RS-Momentum (Động lượng = 100)
              </text>

              {/* Sector 5-Week Trails & Active Head Dots */}
              {sectors.map((sec) => {
                const meta = getQuadrantMeta(sec.quadrant);
                const pts = normalizeTrail(
                  sec.trail_5w,
                  sec.rs_ratio,
                  sec.rs_momentum
                );
                const polyline = pts
                  .map(([rx, ry]) => `${mapX(rx).toFixed(1)},${mapY(ry).toFixed(1)}`)
                  .join(" ");
                const headX = mapX(sec.rs_ratio);
                const headY = mapY(sec.rs_momentum);
                const isSelected = selectedSector === sec.icb_sector;
                const isHovered = hoveredSector === sec.icb_sector;
                const dimmed =
                  selectedSector !== null && !isSelected && !isHovered;

                return (
                  <g
                    key={sec.icb_sector}
                    className="cursor-pointer transition-opacity"
                    opacity={dimmed ? 0.28 : 1}
                    onMouseEnter={() => setHoveredSector(sec.icb_sector)}
                    onMouseLeave={() => setHoveredSector(null)}
                    onClick={() =>
                      onSelectSector(isSelected ? null : sec.icb_sector)
                    }
                  >
                    <polyline
                      points={polyline}
                      fill="none"
                      stroke={meta.stroke}
                      strokeWidth={isSelected || isHovered ? 2.6 : 1.7}
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeOpacity={0.8}
                    />
                    {pts.slice(0, -1).map(([px, py], idx) => (
                      <circle
                        key={idx}
                        cx={mapX(px)}
                        cy={mapY(py)}
                        r={2.5}
                        fill={meta.stroke}
                        fillOpacity={0.35 + idx * 0.12}
                      />
                    ))}
                    <circle
                      cx={headX}
                      cy={headY}
                      r={isSelected || isHovered ? 7.5 : 6}
                      fill={meta.stroke}
                      stroke="#080c14"
                      strokeWidth={2}
                    />
                    <text
                      x={
                        headX < cx
                          ? headX - 10
                          : headX > SVG_W - 150
                            ? headX - 10
                            : headX + 10
                      }
                      y={sec.rs_momentum >= 102.3 ? headY - 10 : headY + 14}
                      textAnchor={
                        headX < cx || headX > SVG_W - 150 ? "end" : "start"
                      }
                      className="fill-inkPrimary text-[10.5px] font-semibold"
                    >
                      {sec.icb_sector}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>

          {/* Keyboard-accessible Sector Filter Chips */}
          <div className="mt-3">
            <div className="mb-1.5 flex items-center justify-between text-[11px] text-inkMuted">
              <span className="flex items-center gap-1">
                <Filter className="h-3 w-3" aria-hidden="true" />
                Chọn nhanh nhóm ngành ICB (hỗ trợ bàn phím):
              </span>
              {selectedSector && (
                <button
                  type="button"
                  onClick={() => onSelectSector(null)}
                  className="inline-flex items-center gap-1 text-brand hover:underline"
                >
                  <X className="h-3 w-3" aria-hidden="true" />
                  Bỏ lọc
                </button>
              )}
            </div>
            <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
              {sectors.map((sec) => {
                const meta = getQuadrantMeta(sec.quadrant);
                const active = selectedSector === sec.icb_sector;
                return (
                  <button
                    key={sec.icb_sector}
                    type="button"
                    aria-pressed={active}
                    onClick={() =>
                      onSelectSector(active ? null : sec.icb_sector)
                    }
                    className={`flex items-center justify-between rounded border px-2.5 py-2 text-left text-xs transition-colors focus:outline-none focus:ring-2 focus:ring-brand ${
                      active
                        ? "border-brand bg-brand/15 text-inkPrimary"
                        : "border-borderSubtle bg-canvas/70 text-inkSecondary hover:border-borderStrong hover:text-inkPrimary"
                    }`}
                  >
                    <div className="min-w-0 pr-2">
                      <div className="truncate font-medium text-inkPrimary">
                        {sec.icb_sector}
                      </div>
                      <div className="mt-0.5 font-mono text-[10px] text-inkMuted tabular-nums">
                        RS {sec.rs_ratio.toFixed(1)} · Mom{" "}
                        {sec.rs_momentum.toFixed(1)}
                        {sec.breadth_above_ma50 !== null &&
                          ` · >MA50 ${Math.round(sec.breadth_above_ma50 * 100)}%`}
                      </div>
                    </div>
                    <span
                      className={`shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-medium ${meta.badgeClass}`}
                    >
                      {meta.labelVi}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </div>

      {/* Right: Quantitative VN30 / HOSE Screener Table */}
      <div className="flex flex-col rounded border border-borderSubtle bg-surface lg:col-span-7">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderSubtle px-4 py-3">
          <div>
            <h2 className="text-sm font-semibold text-inkPrimary">
              Bộ lọc Định lượng VN30 / HOSE (Chuẩn VAS TT200)
            </h2>
            <p className="mt-0.5 text-[11px] text-inkMuted">
              {selectedSector
                ? `Đang lọc theo ngành: ${selectedSector} (${filteredStocks.length} mã)`
                : `Hiển thị ${filteredStocks.length} cổ phiếu trọng điểm · 100% tỷ số tính từ Python VAS Engine`}
            </p>
          </div>
          <div className="relative w-full sm:w-56">
            <Search
              className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-inkMuted"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Tìm mã CP (FPT, HPG...)"
              aria-label="Tìm kiếm mã cổ phiếu hoặc ngành"
              className="w-full rounded border border-borderSubtle bg-canvas py-1.5 pr-3 pl-8 text-xs text-inkPrimary placeholder:text-inkMuted focus:border-brand focus:outline-none"
            />
          </div>
        </div>

        <div className="flex-1 overflow-x-auto">
          {filteredStocks.length === 0 ? (
            <div
              role="status"
              className="flex flex-col items-center justify-center px-6 py-16 text-center"
            >
              <Building2 className="h-8 w-8 text-inkMuted" aria-hidden="true" />
              <p className="mt-2 text-sm font-medium text-inkPrimary">
                Không có cổ phiếu phù hợp bộ lọc
              </p>
              <p className="mt-1 text-xs text-inkMuted">
                Thử xóa từ khóa tìm kiếm hoặc chọn lại toàn bộ nhóm ngành ICB.
              </p>
              <button
                type="button"
                onClick={() => {
                  setSearchQuery("");
                  onSelectSector(null);
                }}
                className="mt-3 rounded border border-brand/40 bg-brand/15 px-3 py-1.5 text-xs font-medium text-brand hover:bg-brand/25"
              >
                Hiển thị tất cả cổ phiếu
              </button>
            </div>
          ) : (
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-borderSubtle bg-elevated/60 text-[11px] font-semibold uppercase tracking-wide text-inkMuted">
                  <th className="px-4 py-2.5">Mã CP & Doanh nghiệp</th>
                  <th className="px-3 py-2.5">Góc RRG</th>
                  <th className="px-3 py-2.5 text-right">ROE</th>
                  <th className="px-3 py-2.5 text-right">Biên Gộp</th>
                  <th className="px-3 py-2.5 text-right">D/E</th>
                  <th className="px-3 py-2.5 text-right">DT YoY</th>
                  <th className="px-3 py-2.5 text-center">Cờ đỏ</th>
                  <th className="px-4 py-2.5 text-right">Hành động</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-borderSubtle/70">
                {filteredStocks.map((item) => {
                  const qMeta = getQuadrantMeta(item.sector_quadrant);
                  return (
                    <tr
                      key={item.ticker}
                      className="transition-colors hover:bg-elevated/45"
                    >
                      <td className="px-4 py-2.5">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-bold text-inkPrimary">
                            {item.ticker}
                          </span>
                          <span className="rounded bg-canvas px-1.5 py-0.5 font-mono text-[10px] text-inkMuted">
                            {item.exchange}
                          </span>
                          {item.is_financial_sector && (
                            <span
                              title="Tổ chức tín dụng áp dụng chuẩn TT49/2014/TT-NHNN (tách riêng với TT200)"
                              className="inline-flex items-center gap-1 rounded border border-warn/30 bg-warn/10 px-1.5 py-0.5 text-[10px] text-warn"
                            >
                              <ShieldAlert className="h-2.5 w-2.5" aria-hidden="true" />
                              VAS Bank
                            </span>
                          )}
                        </div>
                        <div className="mt-0.5 max-w-[230px] truncate text-[11px] text-inkSecondary">
                          {item.name} ·{" "}
                          <span className="text-inkMuted">{item.icb_sector}</span>
                        </div>
                      </td>

                      <td className="px-3 py-2.5">
                        <span
                          className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-medium ${qMeta.badgeClass}`}
                        >
                          <TrendingUp className="h-2.5 w-2.5" aria-hidden="true" />
                          {qMeta.labelVi}
                        </span>
                      </td>

                      <td className="px-3 py-2.5 text-right font-mono tabular-nums text-inkPrimary">
                        {formatPct(item.roe, { fromDecimal: true, digits: 1 })}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums text-inkSecondary">
                        {formatPct(item.gross_margin, {
                          fromDecimal: true,
                          digits: 1,
                        })}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums text-inkSecondary">
                        {formatRatio(item.debt_to_equity, "x", 2)}
                      </td>
                      <td
                        className={`px-3 py-2.5 text-right font-mono tabular-nums ${
                          item.revenue_yoy_growth !== null &&
                          item.revenue_yoy_growth > 0
                            ? "text-bull"
                            : item.revenue_yoy_growth !== null &&
                                item.revenue_yoy_growth < 0
                              ? "text-bear"
                              : "text-inkMuted"
                        }`}
                      >
                        {formatPct(item.revenue_yoy_growth, {
                          fromDecimal: true,
                          signed: true,
                          digits: 1,
                        })}
                      </td>

                      <td className="px-3 py-2.5 text-center">
                        {item.red_flags_count > 0 ? (
                          <span className="inline-flex items-center gap-1 rounded border border-bear/35 bg-bear/15 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-bear">
                            <AlertTriangle className="h-2.5 w-2.5" aria-hidden="true" />
                            {item.red_flags_count}
                          </span>
                        ) : (
                          <span className="font-mono text-[11px] text-bull">0</span>
                        )}
                      </td>

                      <td className="px-4 py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => onAnalyzeTicker(item.ticker)}
                          className="inline-flex items-center gap-1 rounded border border-brand/40 bg-brand/15 px-2.5 py-1 text-[11px] font-semibold text-brand transition-colors hover:bg-brand/25 focus:outline-none focus:ring-2 focus:ring-brand"
                        >
                          <span>Phân tích</span>
                          <ArrowRight className="h-3 w-3" aria-hidden="true" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </section>
  );
}
