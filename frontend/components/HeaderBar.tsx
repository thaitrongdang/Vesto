"use client";

import React from "react";
import {
  Activity,
  BarChart3,
  CandlestickChart,
  CheckCircle2,
  Compass,
  Database,
  Loader2,
  RefreshCw,
  Scale,
  WifiOff,
} from "lucide-react";
import type { ActiveTabId, HealthResponse } from "@/lib/types";

interface HeaderBarProps {
  activeTab: ActiveTabId;
  onTabChange: (tab: ActiveTabId) => void;
  selectedTicker: string;
  availableTickers: string[];
  onTickerChange: (ticker: string) => void;
  health: HealthResponse | null;
  isLiveBackend: boolean;
  isConnecting: boolean;
  onRetryConnect: () => void;
}

const NAV_TABS: {
  id: ActiveTabId;
  label: string;
  shortLabel: string;
  icon: React.ComponentType<{ className?: string }>;
}[] = [
  {
    id: "rrg",
    label: "1. Radar Ngành & Lọc CP",
    shortLabel: "RRG",
    icon: Compass,
  },
  {
    id: "workstation",
    label: "2. Workstation FA × TA",
    shortLabel: "FA × TA",
    icon: CandlestickChart,
  },
  {
    id: "forensic",
    label: "3. Forensic & Critic Lab",
    shortLabel: "Forensic",
    icon: Scale,
  },
  {
    id: "benchmarks",
    label: "4. Dual Evaluation",
    shortLabel: "Eval",
    icon: BarChart3,
  },
];

export function HeaderBar({
  activeTab,
  onTabChange,
  selectedTicker,
  availableTickers,
  onTickerChange,
  health,
  isLiveBackend,
  isConnecting,
  onRetryConnect,
}: HeaderBarProps) {
  const handleTabKeyDown = (
    e: React.KeyboardEvent<HTMLButtonElement>,
    idx: number
  ) => {
    if (e.key === "ArrowRight") {
      e.preventDefault();
      const next = NAV_TABS[(idx + 1) % NAV_TABS.length];
      if (next) onTabChange(next.id);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      const prev = NAV_TABS[(idx - 1 + NAV_TABS.length) % NAV_TABS.length];
      if (prev) onTabChange(prev.id);
    }
  };

  return (
    <header className="sticky top-0 z-30 border-b border-borderSubtle bg-surface/95 backdrop-blur">
      <div className="mx-auto max-w-[1600px] px-4 py-2.5 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Brand + Market Descriptor */}
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded border border-brand/40 bg-brand/15 font-mono text-sm font-bold text-brand">
              V
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-sm font-bold tracking-tight text-inkPrimary sm:text-base">
                  VESTO
                </h1>
                <span className="rounded border border-borderStrong bg-elevated px-1.5 py-0.5 font-mono text-[10px] font-medium text-inkSecondary">
                  VN-EQUITY · HOSE/HNX
                </span>
              </div>
              <p className="hidden text-[11px] text-inkMuted sm:block">
                Top-Down RRG · VAS Multi-Agent Due Diligence · Polars Ichimoku/VSA
              </p>
            </div>
          </div>

          {/* Ticker Quick Switcher + Auto-Sync DB Health Pill */}
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="flex items-center gap-1.5 rounded border border-borderSubtle bg-canvas px-2.5 py-1">
              <label
                htmlFor="vesto-ticker-select"
                className="text-[11px] font-medium text-inkMuted"
              >
                Mã CP
              </label>
              <select
                id="vesto-ticker-select"
                value={selectedTicker}
                onChange={(e) => onTickerChange(e.target.value)}
                className="bg-transparent font-mono text-xs font-semibold text-inkPrimary focus:outline-none"
              >
                {availableTickers.map((tk) => (
                  <option key={tk} value={tk} className="bg-surface text-inkPrimary">
                    {tk}
                  </option>
                ))}
              </select>
            </div>

            {isLiveBackend && health ? (
              <div
                className="flex items-center gap-2 rounded border border-bull/30 bg-bull/10 px-2.5 py-1 text-[11px]"
                title={`PG: ${health.services.postgres} | Qdrant: ${health.services.qdrant} | Redis: ${health.services.redis}`}
              >
                <CheckCircle2 className="h-3.5 w-3.5 text-bull" aria-hidden="true" />
                <span className="font-medium text-bull">Auto-Sync Live</span>
                <span className="inline-flex items-center gap-1 font-mono text-[10px] text-inkSecondary sm:text-[11px]">
                  <Database className="hidden h-3 w-3 text-inkMuted sm:inline" aria-hidden="true" />
                  {health.last_ohlcv_sync_date ?? "Synced"}
                </span>
              </div>
            ) : isConnecting ? (
              <div
                className="flex items-center gap-1.5 rounded border border-brand/35 bg-brand/10 px-2.5 py-1 text-[11px]"
                title="Đang đánh thức Render Cloud API (gói Free có thể mất 15-35 giây ở lần mở đầu tiên)..."
              >
                <Loader2
                  className="h-3.5 w-3.5 animate-spin text-brand"
                  aria-hidden="true"
                />
                <span className="font-medium text-brand">Đang kết nối API…</span>
              </div>
            ) : (
              <button
                type="button"
                onClick={onRetryConnect}
                className="flex items-center gap-1.5 rounded border border-warn/30 bg-warn/10 px-2.5 py-1 text-[11px] transition-colors hover:bg-warn/20 focus:outline-none focus:ring-2 focus:ring-warn"
                title="Không thể kết nối Backend API — bấm để kết nối lại."
              >
                <WifiOff className="h-3.5 w-3.5 text-warn" aria-hidden="true" />
                <span className="font-medium text-warn">Demo Snapshot</span>
                <span className="hidden items-center gap-1 font-mono text-inkSecondary md:inline-flex">
                  <RefreshCw className="h-3 w-3" aria-hidden="true" />
                  Kết nối lại
                </span>
              </button>
            )}
          </div>
        </div>

        {/* WAI-ARIA Tablist Navigation */}
        <nav
          aria-label="Không gian phân tích Vesto"
          className="mt-2.5 flex items-center gap-1 overflow-x-auto pb-0.5"
          role="tablist"
        >
          {NAV_TABS.map((tab, idx) => {
            const Icon = tab.icon;
            const selected = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                role="tab"
                id={`tab-${tab.id}`}
                aria-selected={selected}
                aria-controls={`panel-${tab.id}`}
                tabIndex={selected ? 0 : -1}
                type="button"
                onClick={() => onTabChange(tab.id)}
                onKeyDown={(e) => handleTabKeyDown(e, idx)}
                className={`flex shrink-0 items-center gap-1.5 rounded-t border-b-2 px-3 py-2 text-xs font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-brand/60 ${
                  selected
                    ? "border-brand bg-elevated/80 text-inkPrimary"
                    : "border-transparent text-inkSecondary hover:bg-elevated/40 hover:text-inkPrimary"
                }`}
              >
                <Icon
                  className={`h-3.5 w-3.5 ${
                    selected ? "text-brand" : "text-inkMuted"
                  }`}
                  aria-hidden="true"
                />
                <span className="hidden sm:inline">{tab.label}</span>
                <span className="sm:hidden">{tab.shortLabel}</span>
              </button>
            );
          })}
          <div className="ml-auto hidden items-center gap-1.5 pl-3 text-[11px] text-inkMuted xl:flex">
            <Activity className="h-3.5 w-3.5 text-brand" aria-hidden="true" />
            <span>Zero-Hallucination Math · VAS TT200</span>
          </div>
        </nav>
      </div>
    </header>
  );
}
