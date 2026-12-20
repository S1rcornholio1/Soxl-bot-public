# Soxl-bot-public

## SOXL Core Position Trading

Offline Python research implementation of [Core Position Trading by @EBvek1](https://x.com/EBvek1/status/2134279675169919277). No broker connection or trading credentials required. The example calculations are illustrative. This software submits no orders.

## Verify the strategy

Run with Python 3.11 or later from this directory. No packages or historical data are required for these checks.

    python -m unittest -v
    python audit.py

The tests use synthetic bars. The audit verifies the six Python files against `hashes.txt` before and after testing the example calculations. It checks the five example fills and independently reconstructs the 30-purchase decline and 12-sale recovery. The decline uses ATR equal to 8% of the previous fill, while the five-fill ledger uses a fixed $4 ATR and $400 target.

The engine keeps the equilibrium and trade budget as fractions until sizing. When a tick size is supplied, it rounds each limit to the nearest tick with ties up. Without a tick, a repeating limit is expressed to 28 significant digits, rounded down for a buy or up for a sale. Positions below 30 shares use millionths of a share. Positions of 30 shares or more use whole shares. Sizing reserves one full share. Overlapping limits and partial fills that would round the remaining quantity are rejected.

## Automatic checks

GitHub Actions runs on pull requests targeting `main` and pushes to `main`. It checks tracked filenames and source hashes, runs the tests with and without Python assertions, and verifies the example ledger and stress cases on Python 3.11 and 3.14. The tests use synthetic data. Keep local inputs and results out of Git before pushing. The filename check runs after upload and cannot prevent disclosure.

After an intentional change to a checked Python file, review the diff and refresh the manifest from the repository root. Review the changed hashes alongside the source before committing.

    sha256sum audit.py cpt.py replay.py sensitivity.py test_cpt.py test_replay.py > hashes.txt
    python -m unittest discover -v
    python audit.py

## Optional historical replay

Supply your own authorized, split-adjusted daily SOXL data in bars.csv. Keep it local. Use the header date,open,high,low,close with YYYY-MM-DD dates, ascending, one session per row, at least 15 sessions and positive prices. Include data through 2026 to run every start-year scenario. No market dataset is distributed.

Place `bars.csv` next to `replay.py`. To detect a dropped or changed row, set `SOXL_BARS_SHA256` to the known SHA-256 digest of your verified local CSV before running the audit or replay. Use the same digest on subsequent runs. If it is set, both scripts reject a missing or mismatched default file. Without it, the audit covers source and example math, and replay warns that it can only validate rows. The `path` argument to `replay()` accepts a different local CSV for row validation. A checksum can detect changes to a saved file. It cannot establish that the original feed was complete.

    python replay.py
    python sensitivity.py

The replay initializes $10,000 in shares and $10,000 cash at the first eligible close after 14 bars. It uses prior close and Wilder ATR for next-day orders. It assumes full fills on touch and opening price improvement for gaps. The adverse scenario uses the worst price inside both the daily range and the limit. When the entire range is beyond a limit, that price is the day's high for a buy or its low for a sale. The report counts these cases. An opening crossing takes precedence over a later touch. For ambiguous intraday touches the replay tests both sequences, and start-year comparisons use buys first. Wealth includes withdrawals kept as idle cash. Drawdown uses daily closing wealth. Whole-share rounding in adjusted units can differ from actual historical orders. Fees, spreads, taxes, interest, dividends, queueing and execution delays are excluded. Results do not establish future performance.

## License

The original code and documentation are released under the [MIT License](LICENSE). External materials and third-party market data are excluded.
