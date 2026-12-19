# Soxl-bot-public

## SOXL Core Position Trading

Offline Python research implementation of [Core Position Trading by @EBvek1](https://x.com/EBvek1/status/2134279675169919277). No broker connection or trading credentials required. The example calculations are illustrative. This software submits no orders.

## Verify the strategy

Run with Python 3.11 or later from this directory. No packages or historical data are required for these checks.

    python -m unittest -v
    python audit.py

The audit checks the five example fills and independently reconstructs the 30-purchase decline and 12-sale recovery. The decline uses ATR equal to 8% of the previous fill, while the five-fill ledger uses a fixed $4 ATR and $400 target.

## Optional historical replay

Supply your own authorized, split-adjusted daily SOXL data in bars.csv. Keep it local. Use the header date,open,high,low,close with YYYY-MM-DD dates, ascending, one session per row, at least 15 sessions and positive prices. Include data through 2026 to run every start-year scenario. No market dataset is distributed.

    python replay.py
    python sensitivity.py

The replay initializes $10,000 in shares and $10,000 cash at the first eligible close after 14 bars. It uses prior close and Wilder ATR for next-day orders. It assumes full fills on touch and opening price improvement for gaps. Sensitivity scenarios also fill at limits instead. Wealth includes withdrawals kept as idle cash. Whole-share rounding in adjusted units can differ from actual historical orders. Fees, spreads, taxes, interest, dividends, queueing and execution delays are excluded. Results do not establish future performance.

## License

The original code and documentation are released under the [MIT License](LICENSE). External materials and third-party market data are excluded.
