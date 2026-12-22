"""Hourly Solana reversal bot (paper replay only; no real funds, keys or transactions).

Strategy, chosen by backtesting on the kit's dev window (cold-start 72h
sub-windows) plus a drift-removed block bootstrap of its hourly returns:

- Start half-invested in the two deepest, lowest-volatility majors available
  (SOL and WETH, 25% each), so a first-day rally is not missed entirely while
  the signal history is still short.
- Every 8 hourly bars, rank the universe by cross-sectional reversal: the
  mean of the negated 24h and 36h log returns (expanding lookback while the
  history is shorter). In the dev window the 12-24h cross-sectional return
  correlated about -0.15 with the next 12h relative return, and reversal
  rotations beat momentum rotations and buy-and-hold in both the dev
  sub-windows and the bootstrap.
- Hold up to 4 names that actually fell over the lookback (score > 0), equal
  weight capped at the competition's max weight; cash otherwise. A held name
  is kept while it still ranks in the top 6 (hysteresis), and a rebalance
  whose pick set is unchanged sends no orders, both to cut turnover: each
  rotation pays the 10bps fee, 5bps slippage and pool price impact.
- Names whose modelled price impact for a full-size trade exceeds 14bps are
  skipped (in the dev universe that drops the shallowest, duplicated-beta
  pools), unless that would leave fewer than 4 candidates.
- Slippage caps are left wide open: a tight cap only fills buys into falling
  opens, and in the dev data a negative open gap predicted a further fall
  that hour, so conditional fills hurt rather than helped.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

REBALANCE_EVERY = 8
TOP_N = 4
HYSTERESIS_RANK = 6
LOOKBACKS = (24, 36)
MAX_IMPACT_BPS = 14
INIT_SYMBOLS = ("SOL", "WETH")
INIT_WEIGHT_BPS = 2500
WIDE_SLIPPAGE_BPS = 10000

history = {}  # symbol -> list of closes (ints), oldest first
prev_picks = None
first_tradable_seq = None


def reversal_score(closes):
    """Mean negated log return over the lookbacks; None without enough history."""
    n = len(closes)
    if n < 7 or closes[-1] <= 0:
        return None
    total = 0.0
    for lookback in LOOKBACKS:
        lag = min(lookback, n - 1)
        if closes[-1 - lag] <= 0:
            return None
        total -= math.log(closes[-1] / closes[-1 - lag])
    return total / len(LOOKBACKS)


def target_orders(state, targets):
    """Orders moving the portfolio toward {symbol: weight_bps}, sells first.

    A sell's proceeds never fund a buy in the same reply, so buys are sized
    from the cash on hand; any shortfall is topped up at the next rebalance.
    """
    caps = state.hello["caps"]
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    equity = state.equity
    dust = max(min_notional, equity // 200)
    sells = []
    buys = []
    for symbol in sorted(state.symbols):
        held = state.positions.get(symbol)
        held_value = state.value(symbol, held.qty) if held else 0
        target_value = equity * targets.get(symbol, 0) // 10000
        diff = target_value - held_value
        if diff < -dust and held:
            if target_value <= dust:
                qty = held.qty
            else:
                qty = held.qty * (-diff) // held_value
            if qty > 0:
                sells.append({"side": "sell", "symbol": symbol, "qty": qty,
                              "max_slippage_bps": WIDE_SLIPPAGE_BPS})
        elif diff > dust:
            buys.append((symbol, diff))
    orders = sells[: caps["max_orders_per_bar"]]
    cash = state.cash
    for symbol, diff in buys:
        if len(orders) >= caps["max_orders_per_bar"] or cash < min_notional:
            break
        amount = min(diff, cash, state.weight_room(symbol))
        if amount < min_notional:
            continue
        orders.append({"side": "buy", "symbol": symbol,
                       "notional_quote_units": amount,
                       "max_slippage_bps": WIDE_SLIPPAGE_BPS})
        cash -= amount
    return orders


def pick_targets(state):
    """Reversal picks as {symbol: weight_bps}; {} means hold cash."""
    max_weight = state.hello["caps"]["max_weight_bps"]
    full_size = state.equity * max_weight // 10000
    scored = []
    for symbol in sorted(state.symbols):
        score = reversal_score(history.get(symbol, []))
        if score is not None:
            scored.append((symbol, score))
    if not scored:
        return None
    deep = [(s, sc) for s, sc in scored
            if (state.impact_bps(s, full_size) or 0) <= MAX_IMPACT_BPS]
    candidates = deep if len(deep) >= TOP_N else scored
    ranked = [s for s, _ in sorted(candidates, key=lambda kv: (-kv[1], kv[0]))]
    score_of = dict(candidates)
    picks = []
    if prev_picks:
        picks = [s for s in prev_picks
                 if s in score_of and score_of[s] > 0
                 and ranked.index(s) < HYSTERESIS_RANK]
    for symbol in ranked:
        if len(picks) >= TOP_N:
            break
        if symbol not in picks and score_of[symbol] > 0:
            picks.append(symbol)
    picks = picks[:TOP_N]
    if not picks:
        return {}
    weight = min(max_weight, 10000 // len(picks))
    return {symbol: weight for symbol in picks}


def on_batch(state, batch):
    global prev_picks, first_tradable_seq
    for bar in batch["bars"]:
        history.setdefault(bar["symbol"], []).append(int(bar["c"]))
    if state.warming_up:
        return []
    if first_tradable_seq is None:
        first_tradable_seq = state.seq
    rel = state.seq - first_tradable_seq
    if rel == 0:
        # With a warm-up the history may already support the signal; without
        # one, start half-invested in the majors and let the first
        # rebalance (8 bars in) rotate on an expanding lookback.
        targets = pick_targets(state) if any(
            len(v) >= 25 for v in history.values()) else None
        if targets is None:
            max_weight = state.hello["caps"]["max_weight_bps"]
            init = [s for s in INIT_SYMBOLS if s in state.symbols]
            if not init:
                init = sorted(state.symbols)[:2]
            targets = {s: min(INIT_WEIGHT_BPS, max_weight) for s in init}
        prev_picks = sorted(targets)
        return target_orders(state, targets)
    if rel % REBALANCE_EVERY != 0:
        return []
    targets = pick_targets(state)
    if targets is None:
        return []
    if prev_picks is not None and set(targets) == set(prev_picks):
        return []  # unchanged pick set: skip the turnover
    prev_picks = sorted(targets)
    return target_orders(state, targets)


if __name__ == "__main__":
    makefun_bars.run(on_batch)
