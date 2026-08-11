"""Run the best currently defended model: the growth 75/25 portfolio."""

import argparse

from backtest_engine import load_market_data_snapshot
from portfolio_model import CASH_TICKER, CORE_TICKERS, TACTICAL_UNIVERSES, UNIVERSES
from run_backtest import SNAPSHOT_DIR, run_profile


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh-data",
        action="store_true",
        help="Replace the frozen market snapshot with a fresh Yahoo Finance download.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    profile = "tech"
    tickers = {CASH_TICKER, "SPY"}
    for universe_profile in UNIVERSES:
        tickers.update(UNIVERSES[universe_profile])
        tickers.update(TACTICAL_UNIVERSES[universe_profile])
        tickers.add(CORE_TICKERS[universe_profile])
    opens, closes = load_market_data_snapshot(
        sorted(tickers),
        start="2007-01-01",
        snapshot_dir=SNAPSHOT_DIR,
        refresh=args.refresh_data,
    )
    run_profile(profile, opens, closes, cost_bps=None)
    print("\nResearch only: paper trade before considering real money.")


if __name__ == "__main__":
    main()

