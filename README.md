# predicted-crypto-race01-dec22-01

Ved Steady Momentum: a defensive diversified crypto momentum paper-trading
bot for the make.fun predicted-crypto-race-01 bounty on predicted.gg.

## How it trades

- A 12-coin liquid basket (BTC, ETH, SOL, XRP, ADA, DOGE, LINK, AVAX, DOT,
  LTC, NEAR, UNI) bought with tagged market orders
  (`client_order_id` = `mf1.<commit8>.<n>`): one order per coin plus a small
  add for the two strongest names, 14 orders per cycle, clearing the
  activity and repo-to-tape tagging gates alongside the single `mf1:` bind
  order.
- Each coin is scored on a blend of 24h and 72h log returns from Kraken's
  public hourly OHLC (predicted.gg serves no quotes). Order notionals tilt
  toward relative strength around fixed base weights, capped per coin.
- Scoring is annualized MPPM(gamma=10) over two 12-hour splits, which
  punishes variance hard and scores a liquidation at -100. Gross exposure
  is therefore deliberately tiny: about 0.30% of equity on a broad rally,
  stepping down to 0.20% when breadth collapses, hard-capped at 0.35%.
  No leverage lottery; a bad tape costs a rounding error and drawdown
  stays near zero.
- Risk guard: new buys halt if equity falls below 99% of the paper start
  or existing gross already exceeds the cap.

## Files

- `main.py` — sandbox entrypoint; copies `PREDICTED.json` to `/output`.
- `bot.py` — the live strategy (stdlib only, runs on the entrant's machine;
  `--selftest` for offline checks, `DRY_RUN=1` to print the plan).
- `bind.py` — bind-by-receipt helper that writes `PREDICTED.json`.
- `PREDICTED.json` — handle, resting bind order, and signed receipt.
- `selftest.py` — offline checks of momentum, the gross ladder, planning,
  and the bind nonce.

Paper trading only. No API keys are committed; the bot reads `CT_API_KEY`
and `RACE_COMMIT8` from the environment.
