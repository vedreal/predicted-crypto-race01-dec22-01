"""Ved Steady Momentum: defensive crypto momentum bot for predicted.gg.

Live paper-trading bot for the make.fun predicted-crypto-race-01 bounty.
Runs on the entrant's own machine (stdlib only, no keys committed): reads
hourly closes from Kraken's public OHLC endpoint (predicted.gg serves no
quotes), scores a 12-coin liquid basket on 24h/72h relative momentum, and
places tagged market orders on predicted.gg with client_order_id
"mf1.<commit8>.<n>".

Scoring is annualized MPPM(gamma=10) over two 12-hour splits. Gamma=10
punishes variance quadratically and scores a liquidation at -100, so this
bot is deliberately tiny: gross exposure is capped near 0.3% of equity,
diversified across the whole basket with a per-coin cap, no leverage
lottery. A bad tape then costs a rounding error, drawdown stays near
zero, and steady small positive drift is the only thing that can move
the score. Fourteen orders are planned per cycle: one per basket coin
plus a small add for the two strongest names.

Env: CT_API_KEY, RACE_COMMIT8 (first 8 hex of the submitted commit),
optional PREDICTED_API_URL / CT_API_URL, DRY_RUN=1 to print the plan only,
START_N to offset the tag counter. Run with --selftest for offline checks.
"""

from __future__ import annotations

import json
import math
import os
import sys
import urllib.error
import urllib.request

ASSET_CLASS = "crypto"
TIME_IN_FORCE = "gtc"

# (predicted.gg symbol, Kraken pair, base weight)
BASKET = [
    ("BTC-USD", "XBTUSD", 0.20),
    ("ETH-USD", "ETHUSD", 0.16),
    ("SOL-USD", "SOLUSD", 0.10),
    ("XRP-USD", "XRPUSD", 0.08),
    ("ADA-USD", "ADAUSD", 0.06),
    ("DOGE-USD", "DOGEUSD", 0.06),
    ("LINK-USD", "LINKUSD", 0.06),
    ("AVAX-USD", "AVAXUSD", 0.05),
    ("DOT-USD", "DOTUSD", 0.05),
    ("LTC-USD", "LTCUSD", 0.06),
    ("NEAR-USD", "NEARUSD", 0.06),
    ("UNI-USD", "UNIUSD", 0.06),
]

MAX_COIN_WEIGHT = 0.30
MIN_ORDER_USD = 5.0
# Risk guard: halt new buys if equity has drawn down more than 1% from
# the 100k paper start, or if existing gross already exceeds the cap.
# With MPPM(gamma=10) protecting the left tail matters more than entry.
EQUITY_FLOOR = 99_000.0
# Hard cap on gross exposure (~0.3% of equity): with gamma=10 the
# variance penalty grows quadratically, so the book stays a sliver of
# equity and a liquidation stays impossible in practice.
MAX_GROSS = 0.0035


def http_json(url, payload=None, api_key=None, timeout=30):
    data = None if payload is None else json.dumps(payload).encode()
    headers = {"Accept": "application/json", "User-Agent": "ved-steady-momentum/1.0"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, data=data, headers=headers,
                                 method="GET" if payload is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"HTTP {exc.code} {url}: {exc.read().decode(errors='replace')[:300]}"
        ) from exc


def kraken_closes(pair):
    doc = http_json(
        f"https://api.kraken.com/0/public/OHLC?pair={pair}&interval=60",
        timeout=20)
    result = doc.get("result") or {}
    keys = [k for k in result if k != "last"]
    if not keys:
        raise RuntimeError(f"no Kraken OHLC for {pair}: {doc.get('error')}")
    return [float(row[4]) for row in result[keys[0]]]


def momentum_score(closes):
    """Blend of 24h and 72h log returns; 0 when history is too short."""
    if len(closes) < 25 or closes[-1] <= 0:
        return 0.0
    r24 = math.log(closes[-1] / closes[-25])
    r72 = math.log(closes[-1] / closes[-73]) if len(closes) >= 73 else r24
    return 0.65 * r24 + 0.35 * r72


def gross_for_breadth(breadth, median_score):
    """Tiny exposure ladder: 0.30% of equity at best, 0.20% when weak."""
    if breadth >= 0.75 and median_score > 0:
        return 0.0030
    if breadth >= 0.55 and median_score > -0.005:
        return 0.0027
    if breadth >= 0.35:
        return 0.0023
    return 0.0020


def plan_orders(equity, scores):
    """Return [(symbol, notional_usd)] for one entry cycle (14 orders).

    Every basket coin gets an order, plus a small add for the two
    strongest names, so one cycle clears the >=10 window-fill gate with
    margin. Notionals tilt by momentum around base weights, capped per
    coin, and scale to the breadth-driven gross target.
    """
    ordered = sorted(scores.values())
    median = ordered[len(ordered) // 2] if ordered else 0.0
    breadth = (sum(1 for s in scores.values() if s > 0) / len(scores)
               if scores else 0.0)
    gross = min(MAX_GROSS, gross_for_breadth(breadth, median))

    raw = {}
    for symbol, _pair, base in BASKET:
        tilt = math.exp(max(-0.6, min(0.6, 8.0 * (scores.get(symbol, 0.0) - median))))
        raw[symbol] = base * tilt
    total = sum(raw.values())
    weights = {s: min(MAX_COIN_WEIGHT, w / total) for s, w in raw.items()}
    wsum = sum(weights.values())
    weights = {s: w / wsum for s, w in weights.items()}

    plan = []
    for symbol, _pair, _base in BASKET:
        notional = equity * gross * 0.92 * weights[symbol]
        if notional >= MIN_ORDER_USD:
            plan.append((symbol, round(notional, 2)))
    strongest = sorted(scores, key=lambda s: scores[s], reverse=True)[:2]
    for symbol in strongest:
        notional = equity * gross * 0.04
        if notional >= MIN_ORDER_USD:
            plan.append((symbol, round(notional, 2)))
    return plan


def main():
    if "--selftest" in sys.argv:
        return selftest()
    api_key = os.environ.get("CT_API_KEY", "").strip()
    commit8 = os.environ.get("RACE_COMMIT8", "").strip().lower()
    base_url = (os.environ.get("PREDICTED_API_URL", "").strip()
                or os.environ.get("CT_API_URL", "").strip()
                or "https://api.predicted.gg")
    dry_run = os.environ.get("DRY_RUN", "") == "1"
    start_n = int(os.environ.get("START_N", "1"))
    if not dry_run and (not api_key or len(commit8) != 8):
        print("CT_API_KEY and RACE_COMMIT8 (8 hex) are required", file=sys.stderr)
        return 2

    scores = {}
    for symbol, pair, _base in BASKET:
        scores[symbol] = momentum_score(kraken_closes(pair))
        print(f"{symbol}: score {scores[symbol]:+.4f}")

    equity = 100_000.0
    if not dry_run:
        account = http_json(f"{base_url}/v1/account", api_key=api_key)
        equity = float(account.get("equity") or 0.0)
        if equity <= 0:
            print("account equity unavailable", file=sys.stderr)
            return 1
        if equity < EQUITY_FLOOR:
            print(f"risk guard: equity {equity:.2f} below floor "
                  f"{EQUITY_FLOOR:.2f}, halting new buys", file=sys.stderr)
            return 1
        positions = http_json(f"{base_url}/v1/positions", api_key=api_key)
        existing_gross = 0.0
        for item in positions.get("items", []):
            qty = abs(float(item.get("qty") or 0.0))
            mark = float(item.get("mark_price") or 0.0)
            existing_gross += qty * mark
        if existing_gross > equity * MAX_GROSS * 1.5:
            print(f"risk guard: existing gross {existing_gross:.2f} already "
                  f"above cap, halting new buys", file=sys.stderr)
            return 1
        print(f"risk guard ok: equity {equity:.2f} existing gross "
              f"{existing_gross:.2f}")

    plan = plan_orders(equity, scores)
    gross = sum(n for _s, n in plan) / equity if equity else 0.0
    print(f"equity {equity:.2f} gross {gross:.4f} orders {len(plan)}")
    for offset, (symbol, notional) in enumerate(plan):
        n = start_n + offset
        client_order_id = f"mf1.{commit8 or 'dryrun00'}.{n}"
        print(f"  {client_order_id} buy {symbol} ${notional:.2f}")
        if dry_run:
            continue
        accepted = http_json(f"{base_url}/v1/orders", payload={
            "client_order_id": client_order_id,
            "symbol": symbol,
            "asset_class": ASSET_CLASS,
            "side": "buy",
            "type": "market",
            "notional": f"{notional:.2f}",
            "time_in_force": TIME_IN_FORCE,
        }, api_key=api_key)
        order = accepted.get("order") or {}
        print(f"    -> status {order.get('status')} filled {order.get('filled_qty')}")
    return 0


def selftest():
    weights = sum(w for _s, _p, w in BASKET)
    assert abs(weights - 1.0) < 1e-9, weights
    assert len(BASKET) == 12
    rising = [100.0 * (1.001 ** i) for i in range(80)]
    falling = [100.0 * (0.999 ** i) for i in range(80)]
    assert momentum_score(rising) > 0
    assert momentum_score(falling) < 0
    assert momentum_score([100.0] * 10) == 0.0
    assert gross_for_breadth(0.9, 0.01) == 0.0030
    assert gross_for_breadth(0.1, -0.02) == 0.0020
    weak = {s: -0.02 for s, _p, _w in BASKET}
    plan = plan_orders(100_000.0, weak)
    assert len(plan) == 14, plan
    assert sum(n for _s, n in plan) <= 100_000.0 * MAX_GROSS + 1, plan
    strong = {s: 0.02 for s, _p, _w in BASKET}
    plan = plan_orders(100_000.0, strong)
    assert len(plan) == 14
    assert abs(sum(n for _s, n in plan) - 300.0) < 2.0, plan
    print("selftest OK: basket, momentum, gross ladder, 14-order plan")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
