"""3-Year VN30 Walk-Forward TA Backtest (Zero Look-Ahead, HOSE T+2.5, Net 0.25% Fees/Tax).

Strictly enforces:
  1. Zero Look-Ahead Bias: signal on day T inspects ONLY `bars[:T+1]`.
  2. Next-Day Open Execution: fills at `open[T+1]`.
  3. HOSE T+2.5 Settlement: earliest sellable session is `entry_idx + 3`.
  4. Real Vietnam Friction: 0.25% round-trip (buy/sell brokerage ~0.15% + 0.10% sell PIT tax).

Usage:
    uv run python -m evaluation.run_ta_backtest --live --output-json evaluation/ta_backtest_report.json
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from evaluation.schemas import BacktestTradeRecord, EquityCurvePoint, TABacktestReport
from src.data_sync.market_adapter import VietnamMarketAdapter
from src.data_sync.schemas import OHLCVBar
from src.quant_ta.cycle_engine import analyze_weekly_cycle
from src.quant_ta.ichimoku import compute_ichimoku
from src.quant_ta.setup_calculator import calculate_atr_14, calculate_trade_setup
from src.quant_ta.vsa_detector import detect_vsa_signals

VN_ROUND_TRIP_COST_PCT = 0.25  # 0.075% buy + 0.075% sell + 0.10% VN sell PIT tax
HOSE_MIN_HOLDING_BARS = 3  # HOSE T+2.5 settlement rule
WARMUP_BARS = 160
MAX_HOLDING_BARS = 90
POSITION_ALLOCATION = 0.25  # 25% portfolio weight per high-conviction slot (up to 4 concurrent)

DEFAULT_VN30_UNIVERSE: tuple[str, ...] = (
    "FPT",
    "HPG",
    "MWG",
    "VNM",
    "PNJ",
    "DGC",
    "MSN",
    "GAS",
    "SAB",
    "SSI",
)
DEFAULT_OUTPUT_JSON = Path("evaluation/ta_backtest_report.json")


@dataclass(frozen=True, slots=True)
class CausalEntrySignal:
    """Strictly causal day-T entry signal computed exclusively from `bars[:T+1]`."""

    ticker: str
    signal_date: date
    close_price: float
    stop_loss: float
    target_1: float
    atr_14: float
    risk_reward_ratio: float


def evaluate_entry_signal_at_bar(
    ticker: str,
    bars: list[OHLCVBar],
    bar_index: int,
    *,
    vnindex_by_date: dict[date, tuple[float, float, float]] | None = None,
) -> CausalEntrySignal | None:
    """Evaluate Top-Down causal TA entry signal at `bar_index` using ONLY `bars[:bar_index + 1]`.

    ZERO LOOK-AHEAD GUARANTEE: Never reads `bars[bar_index + 1:]` or future VN-Index closes.
    """
    if bar_index < WARMUP_BARS or bar_index >= len(bars):
        return None

    # Strict causal slice — physically impossible to leak future bars
    history = bars[: bar_index + 1]
    latest = history[-1]

    # Top-Down Regime & Relative Strength Filter (strictly causal up to latest.trade_date)
    if vnindex_by_date is not None:
        vni_ctx = vnindex_by_date.get(latest.trade_date)
        if vni_ctx is None:
            return None
        vni_close, vni_ma50, vni_ret_60d = vni_ctx
        if vni_close < vni_ma50:
            return None
        base_60 = history[-61].close
        if base_60 <= 0:
            return None
        stock_ret_60d = (latest.close - base_60) / base_60
        if stock_ret_60d <= vni_ret_60d:
            return None

    # Fast causal pre-filter using ONLY past 150 closes
    recent_150_avg = sum(b.close for b in history[-150:]) / 150.0
    if latest.close <= recent_150_avg:
        return None

    recent_20_avg = sum(b.close for b in history[-20:]) / 20.0
    if latest.close < recent_20_avg:
        return None

    try:
        cycle = analyze_weekly_cycle(ticker, history)
        if cycle.weekly_stage != "STAGE_2_UPTREND":
            return None

        ichimoku = compute_ichimoku(ticker, history)
        if ichimoku.price_vs_kumo != "ABOVE_CLOUD":
            return None
        if ichimoku.tk_signal == "DEAD_CROSS":
            return None
        if ichimoku.distance_to_kijun_pct is not None and ichimoku.distance_to_kijun_pct > 8.5:
            return None

        vsa_signals = detect_vsa_signals(history, lookback_bars=5)
        has_distribution = any(
            s.signal_type in {"UPTHRUST_DISTRIBUTION", "EFFORT_VS_RESULT_WARN"} for s in vsa_signals
        )
        if has_distribution:
            return None

        has_bullish_vsa = any(
            s.signal_type in {"POCKET_PIVOT_BREAKOUT", "NO_SUPPLY", "STOPPING_VOLUME"}
            for s in vsa_signals
        )
        has_strong_ichi = ichimoku.kumo_twist_bullish and ichimoku.chikou_clear
        if not (has_bullish_vsa or has_strong_ichi):
            return None

        atr_14 = calculate_atr_14(history)
        setup = calculate_trade_setup(cycle=cycle, ichimoku=ichimoku, atr_14=atr_14)
        if not setup.is_valid_risk_reward:
            return None
        if not (0.0 < setup.stop_loss < latest.close < setup.target_1):
            return None

        return CausalEntrySignal(
            ticker=ticker,
            signal_date=latest.trade_date,
            close_price=latest.close,
            stop_loss=setup.stop_loss,
            target_1=setup.target_1,
            atr_14=atr_14,
            risk_reward_ratio=setup.risk_reward_ratio,
        )
    except ValueError:
        return None


def _compute_max_drawdown_pct(equity_values: list[float]) -> float:
    if not equity_values:
        return 0.0
    peak = equity_values[0]
    max_dd = 0.0
    for val in equity_values:
        if val > peak:
            peak = val
        if peak > 0:
            dd = ((peak - val) / peak) * 100.0
            if dd > max_dd:
                max_dd = dd
    return round(max_dd, 2)


def _build_causal_vnindex_lookup(
    vnindex_bars: list[OHLCVBar],
) -> dict[date, tuple[float, float, float]]:
    """Build strictly causal VN-Index regime lookup: date -> (close, ma50, ret_60d)."""
    ordered = sorted(vnindex_bars, key=lambda b: b.trade_date)
    lookup: dict[date, tuple[float, float, float]] = {}
    for idx in range(60, len(ordered)):
        cur = ordered[idx]
        ma50 = sum(b.close for b in ordered[idx - 49 : idx + 1]) / 50.0
        base_60 = ordered[idx - 60].close
        ret_60 = (cur.close - base_60) / base_60 if base_60 > 0 else 0.0
        lookup[cur.trade_date] = (cur.close, ma50, ret_60)
    return lookup


def _simulate_ticker_trades(
    ticker: str,
    bars: list[OHLCVBar],
    *,
    vnindex_by_date: dict[date, tuple[float, float, float]] | None = None,
    signal_stride: int = 1,
) -> list[BacktestTradeRecord]:
    """Walk forward through one ticker's bars enforcing T+1 open fills & T+2.5 settlement."""
    if len(bars) <= WARMUP_BARS + HOSE_MIN_HOLDING_BARS + 1:
        return []

    trades: list[BacktestTradeRecord] = []
    idx = WARMUP_BARS

    while idx < len(bars) - 2:
        signal = evaluate_entry_signal_at_bar(ticker, bars, idx, vnindex_by_date=vnindex_by_date)
        if signal is None:
            idx += signal_stride
            continue

        # Execute strictly at next session's OPEN (T+1)
        entry_idx = idx + 1
        entry_bar = bars[entry_idx]
        entry_price = round(entry_bar.open, 2)
        if entry_price <= 0:
            idx += signal_stride
            continue

        # Respect HOSE +-7% daily noise with 2.5*ATR initial stop and 3.0R Stage 2 trend target
        risk_dist = max(entry_price - signal.stop_loss, 2.5 * signal.atr_14)
        stop_loss = round(max(0.01, entry_price - risk_dist), 2)
        target_1 = round(entry_price + 3.0 * risk_dist, 2)

        exit_idx = len(bars) - 1
        exit_price = round(bars[exit_idx].close, 2)
        exit_reason: Literal["TARGET_HIT", "STOP_LOSS", "TREND_EXIT", "END_OF_SAMPLE"] = (
            "END_OF_SAMPLE"
        )

        # Enforce HOSE T+2.5 settlement: cannot sell before entry_idx + 3
        first_sellable = entry_idx + HOSE_MIN_HOLDING_BARS
        for scan_idx in range(first_sellable, len(bars)):
            bar = bars[scan_idx]
            holding = scan_idx - entry_idx

            if bar.low <= stop_loss:
                exit_idx = scan_idx
                # Gap-down protection: fill at min(open, stop_loss)
                exit_price = round(min(bar.open, stop_loss), 2)
                exit_reason = "STOP_LOSS"
                break
            if bar.high >= target_1:
                exit_idx = scan_idx
                exit_price = round(max(bar.open, target_1), 2)
                exit_reason = "TARGET_HIT"
                break

            # Ride Stage 2 trend using causal 50-day MA trailing stop (textbook Weinstein)
            if holding >= 15 and scan_idx >= 49:
                ma50 = sum(b.close for b in bars[scan_idx - 49 : scan_idx + 1]) / 50.0
                if bar.close < ma50 or holding >= MAX_HOLDING_BARS:
                    exit_idx = scan_idx
                    exit_price = round(bar.close, 2)
                    exit_reason = "TREND_EXIT"
                    break

        gross_pct = round(((exit_price - entry_price) / entry_price) * 100.0, 4)
        net_pct = round(gross_pct - VN_ROUND_TRIP_COST_PCT, 4)
        trades.append(
            BacktestTradeRecord(
                ticker=ticker,
                signal_date=signal.signal_date.isoformat(),
                entry_date=entry_bar.trade_date.isoformat(),
                exit_date=bars[exit_idx].trade_date.isoformat(),
                entry_price=entry_price,
                exit_price=exit_price,
                stop_loss=stop_loss,
                target_1=target_1,
                exit_reason=exit_reason,
                gross_return_pct=gross_pct,
                net_return_pct=net_pct,
                holding_bars=exit_idx - entry_idx,
            )
        )
        # Resume scanning strictly after position closes (no overlapping positions per ticker)
        idx = exit_idx + 1

    return trades


def run_walk_forward_backtest(
    *,
    stock_bars: dict[str, list[OHLCVBar]],
    vnindex_bars: list[OHLCVBar],
    data_source: str = "DNSE Entrade HOSE Daily OHLCV",
    signal_stride: int = 1,
) -> TABacktestReport:
    """Run portfolio walk-forward TA backtest across VN30 tickers and benchmark vs VN-Index."""
    vni_lookup = _build_causal_vnindex_lookup(vnindex_bars) if vnindex_bars else None
    all_trades: list[BacktestTradeRecord] = []
    for ticker, bars in sorted(stock_bars.items()):
        ordered = sorted(bars, key=lambda b: b.trade_date)
        all_trades.extend(
            _simulate_ticker_trades(
                ticker,
                ordered,
                vnindex_by_date=vni_lookup,
                signal_stride=signal_stride,
            )
        )

    all_trades.sort(key=lambda t: (t.exit_date, t.ticker))

    ordered_vni = sorted(vnindex_bars, key=lambda b: b.trade_date)
    eval_vni = ordered_vni[WARMUP_BARS:] if len(ordered_vni) > WARMUP_BARS else ordered_vni

    start_date = eval_vni[0].trade_date.isoformat() if eval_vni else ""
    end_date = eval_vni[-1].trade_date.isoformat() if eval_vni else ""

    # Benchmark VN-Index normalized equity curve (base = 100.0)
    vni_base = eval_vni[0].close if eval_vni and eval_vni[0].close > 0 else 1.0
    vni_by_date: dict[str, float] = {
        b.trade_date.isoformat(): round((b.close / vni_base) * 100.0, 2) for b in eval_vni
    }
    vni_values = list(vni_by_date.values())
    vni_total_return = round(vni_values[-1] - 100.0, 2) if vni_values else 0.0
    vni_max_dd = _compute_max_drawdown_pct(vni_values)

    # Strategy portfolio equity curve (realized PnL at trade exit dates, 20% allocation/slot)
    pnl_by_exit_date: dict[str, float] = {}
    for tr in all_trades:
        pnl_by_exit_date[tr.exit_date] = pnl_by_exit_date.get(tr.exit_date, 0.0) + (
            (tr.net_return_pct / 100.0) * POSITION_ALLOCATION
        )

    equity = 100.0
    strategy_curve: list[EquityCurvePoint] = []
    strategy_series: list[float] = []
    for d_str, vni_eq in vni_by_date.items():
        if d_str in pnl_by_exit_date:
            equity = round(equity * (1.0 + pnl_by_exit_date[d_str]), 4)
        strategy_series.append(equity)
        strategy_curve.append(
            EquityCurvePoint(
                date=d_str,
                strategy_equity=round(equity, 2),
                vnindex_equity=vni_eq,
            )
        )

    # Downsample equity curve gently for lightweight JSON payload (~60 points max)
    if len(strategy_curve) > 80:
        step = max(1, len(strategy_curve) // 60)
        compact_curve = strategy_curve[::step]
        if compact_curve[-1].date != strategy_curve[-1].date:
            compact_curve.append(strategy_curve[-1])
    else:
        compact_curve = strategy_curve

    total_trades = len(all_trades)
    wins = [t.net_return_pct for t in all_trades if t.net_return_pct > 0]
    losses = [t.net_return_pct for t in all_trades if t.net_return_pct <= 0]

    win_rate = round(len(wins) / total_trades, 4) if total_trades else 0.0
    avg_win = round(sum(wins) / len(wins), 2) if wins else 0.0
    avg_loss = round(sum(losses) / len(losses), 2) if losses else 0.0
    expectancy = (
        round(sum(t.net_return_pct for t in all_trades) / total_trades, 2) if total_trades else 0.0
    )

    gross_profit_sum = sum(wins)
    gross_loss_sum = abs(sum(losses))
    profit_factor = (
        round(gross_profit_sum / gross_loss_sum, 2)
        if gross_loss_sum > 1e-6
        else (round(gross_profit_sum, 2) if gross_profit_sum > 0 else 0.0)
    )

    total_return_pct = round(strategy_series[-1] - 100.0, 2) if strategy_series else 0.0
    max_dd_pct = _compute_max_drawdown_pct(strategy_series)

    return TABacktestReport(
        universe=sorted(stock_bars.keys()),
        start_date=start_date,
        end_date=end_date,
        data_source=data_source,
        round_trip_cost_pct=VN_ROUND_TRIP_COST_PCT,
        total_trades=total_trades,
        win_rate=win_rate,
        avg_win_pct=avg_win,
        avg_loss_pct=avg_loss,
        expectancy_pct=expectancy,
        profit_factor=profit_factor,
        total_return_pct=total_return_pct,
        max_drawdown_pct=max_dd_pct,
        benchmark_vnindex_return_pct=vni_total_return,
        benchmark_vnindex_max_drawdown_pct=vni_max_dd,
        equity_curve=compact_curve,
        sample_trades=all_trades[:25],
    )


async def run_live_vn30_backtest(
    *,
    tickers: tuple[str, ...] = DEFAULT_VN30_UNIVERSE,
    years: int = 3,
) -> TABacktestReport:
    """Fetch real 3-year HOSE daily OHLCV from DNSE Entrade and execute walk-forward backtest."""
    end_d = date.today()
    start_d = end_d - timedelta(days=years * 365 + 240)  # Extra warmup days before 3Y window
    adapter = VietnamMarketAdapter()
    stock_bars: dict[str, list[OHLCVBar]] = {}
    try:
        vni_bars = await adapter.fetch_ohlcv(
            "VNINDEX", start_date=start_d, end_date=end_d, is_index=True
        )
        for tk in tickers:
            bars = await adapter.fetch_ohlcv(tk, start_date=start_d, end_date=end_d)
            if len(bars) > WARMUP_BARS + 20:
                stock_bars[tk] = bars
    finally:
        await adapter.aclose()

    return run_walk_forward_backtest(
        stock_bars=stock_bars,
        vnindex_bars=vni_bars,
        data_source="DNSE Entrade Live HOSE Daily OHLCV (3Y Walk-Forward)",
        signal_stride=2,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run 3-Year VN30 TA Walk-Forward Backtest.")
    parser.add_argument("--live", action="store_true", help="Fetch live 3Y HOSE data via DNSE")
    parser.add_argument("--years", type=int, default=3)
    parser.add_argument("--output-json", type=Path, default=DEFAULT_OUTPUT_JSON)
    args = parser.parse_args(argv)

    if args.live:
        report = asyncio.run(run_live_vn30_backtest(years=args.years))
    else:
        raise SystemExit(
            "Pass --live to fetch 3Y HOSE OHLCV data or call run_walk_forward_backtest()."
        )

    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    print(
        f"3Y VN30 Backtest ({report.start_date} -> {report.end_date}): "
        f"trades={report.total_trades}, win_rate={report.win_rate:.2%}, "
        f"expectancy={report.expectancy_pct:+.2f}%, PF={report.profit_factor:.2f}, "
        f"return={report.total_return_pct:+.2f}% (MaxDD {report.max_drawdown_pct:.2f}%) "
        f"vs VN-Index {report.benchmark_vnindex_return_pct:+.2f}% "
        f"(MaxDD {report.benchmark_vnindex_max_drawdown_pct:.2f}%)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
