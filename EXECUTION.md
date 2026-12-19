# SOXL execution sensitivity

Run Python 3.11+ from the repository root. No broker, secrets, new dependencies or order submission. The original trading engine and its defaults are unchanged.

- Run `python -m unittest -v` and `python audit.py` without historical data.
- For the full comparison supply two local files in the README CSV format, with the same sessions from July 27, 2020 through December 18, 2026. Use split-adjusted prices in bars.csv and unadjusted prices in raw.csv. Keep both private. Run `python execution_check.py` followed by `python stress_execution.py`.
- The native replay applies [Direxion’s 15-for-1 split](https://www.direxion.com/uploads/Direxion-Announces-Forward-and-Reverse-Splits-of-Five-ETFs.pdf) before orders on March 2, 2021. It adjusts the position, benchmark, ATR and previous close together. Initial purchase assumes a fractional allocation. Neither simulation accounts for dividends, interest, fees, queue priority or taxes.

## What the tests measure

Capture interpolates between the limit (0%) and a favorable opening print (100%). Intermediate prices are hypothetical. The limit-only case is a stress bound on individual prices, not an estimate of actual fills or a bound on final wealth. Cash retained affects later sizing. Direct improvement sums the price benefit over limits along each run's own path. Previous cross counts orders whose limit was already favorable relative to the previous close. This distinguishes price improvement from overnight movement.

The randomized check uses 200,000 isolated account/order cases, including skipped orders, invalid fills, partial executions, and threshold balances. It checks accounting invariants, not trading profitability.

Missed-order sensitivity uses 100 random seeds per combination of capture and miss rate. It requires price to penetrate the limit by a cent. Unresolved intraday ties assume buy first. These runs reuse one price history and do not represent independent markets or probabilities of future returns. Withdrawals stay in total wealth as idle cash. Use only for research. Further validation requires timestamped orders and fills.
