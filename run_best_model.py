"""Run the best currently defended model: the growth 75/25 portfolio."""

from backtest_engine import download_market_data
from portfolio_model import CASH_TICKER, CORE_TICKERS, TACTICAL_UNIVERSES, UNIVERSES
from run_backtest import run_profile


def main() -> None:
    profile = "tech"
    tickers = {
        CASH_TICKER,
        "SPY",
        CORE_TICKERS[profile],
        *UNIVERSES[profile],
        *TACTICAL_UNIVERSES[profile],
    }
    print("Downloading adjusted daily data for the selected growth model...")
    opens, closes = download_market_data(sorted(tickers), start="2007-01-01")
    run_profile(profile, opens, closes, cost_bps=None)
    print("\nResearch only: paper trade before considering real money.")


if __name__ == "__main__":
    main()

