"""Solana hourly bars bot: equal-weight start, then 12h momentum rotation.

Protocol: agent-fun/bars-replay/v1. The harness sends a hello message, then
one batch per hourly bar; this bot answers every batch with orders. Orders
decided on a bar fill at the next bar's open (latency_bars = 1), paying the
modelled fee, slippage and pool-depth price impact.

Strategy, chosen for a short 72h forward window where the prize requires
beating an equal-weight buy-and-hold of the same seven symbols:

1. Start like buy-and-hold: on the first tradable batch, buy an equal slice
   of every priced symbol. In a rising window this keeps the bot invested
   from the first fill instead of waiting for a signal that may never come.
2. Every 12 bars (first at bar 12), rank symbols by trailing return over
   up to 24 bars of closes seen so far. Keep the top six whose trailing
   return is positive; sell every held symbol outside that target set.
   Dropping only the weakest names (rather than rotating into a tight
   top-five) measured better in paired stress checks: less churn, less
   cash drag in rising windows, while the positive-return gate still
   steps into cash when the whole complex is falling, which is where
   buy-and-hold bleeds most.
3. Buys are deferred one batch after any sells, because a sell's proceeds
   land at the next open and cannot fund a buy in the same reply. Target
   symbols are topped up toward 24% of equity each (just under the 25%
   weight cap), scaled down pro-rata when cash is short.

The parameters were picked on rolling 72h windows of the dev data plus
joint block-bootstrap paths (raw, drift-neutral and drift-flipped), scoring
the paired excess over buy-and-hold rather than the dev score alone:
faster rotation and tighter gates won on dev but whipsawed under stress.
Deterministic: no clock, no environment, no randomness.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

REBALANCE_EVERY = 12        # bars between rotation checks
LOOKBACK = 24               # trailing-return window in bars (capped by history)
KEEP_TOP = 6                # symbols held after a rotation
GATE = 0.0                  # trailing return must be positive to stay in target
TARGET_WEIGHT = 0.24        # top-up goal per target symbol, under the 25% cap
MIN_TOPUP_FRACTION = 0.01   # skip top-ups under 1% of equity: fee churn, no signal
MAX_SLIPPAGE_BPS = 300      # room for impact + next-open move, still bounded

closes = {}                 # symbol -> [close, ...] in arrival order
started = False             # initial equal-weight buy sent
pending_target = None       # target symbols whose buys wait for sell proceeds


def trailing_return(symbol):
    """Return over the last LOOKBACK bars, or None without enough history."""
    hist = closes.get(symbol, [])
    if len(hist) < 7:
        return None
    span = min(LOOKBACK, len(hist) - 1)
    then = hist[-1 - span]
    if then <= 0:
        return None
    return hist[-1] / then - 1.0


def held_value(state, symbol):
    pos = state.positions.get(symbol)
    if pos is None or pos.qty <= 0:
        return 0
    return state.value(symbol, pos.qty)


def buy_orders(state, targets):
    """Top each target up toward TARGET_WEIGHT of equity, cash permitting."""
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    goal = int(state.equity * TARGET_WEIGHT)
    min_topup = max(min_notional, int(state.equity * MIN_TOPUP_FRACTION))
    wants = []
    for symbol in targets:
        room = state.weight_room(symbol)
        held = held_value(state, symbol)
        want = min(goal - held, room)
        # A fresh position always counts; topping up a held one must clear
        # the 1%-of-equity floor or it is churn that only pays fees.
        if want >= (min_notional if held == 0 else min_topup):
            wants.append([symbol, want])
    total = sum(w for _, w in wants)
    if total > state.cash and total > 0:
        # Scale pro-rata so the reply never promises cash it does not have.
        wants = [[s, w * state.cash // total] for s, w in wants]
    return [
        {
            "side": "buy",
            "symbol": symbol,
            "notional_quote_units": want,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }
        for symbol, want in wants
        if want >= min_notional
    ]


def on_batch(state, batch):
    global started, pending_target
    for bar in batch["bars"]:
        closes.setdefault(bar["symbol"], []).append(int(bar["c"]))
    if state.warming_up:
        return []

    symbols = [s["symbol"] for s in state.hello["symbols"]]
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])

    if not started:
        priced = [s for s in symbols if state.close(s) is not None]
        if not priced:
            return []
        started = True
        slice_size = min(state.cash // len(priced), state.weight_room(priced[0]))
        if slice_size < min_notional:
            return []
        return [
            {
                "side": "buy",
                "symbol": symbol,
                "notional_quote_units": slice_size,
                "max_slippage_bps": MAX_SLIPPAGE_BPS,
            }
            for symbol in priced
        ]

    orders = []
    if pending_target is not None:
        # Sell proceeds landed at this bar's open; fund the rotation buys now.
        orders.extend(buy_orders(state, pending_target))
        pending_target = None

    if state.seq >= REBALANCE_EVERY and state.seq % REBALANCE_EVERY == 0 and not orders:
        ranked = []
        for symbol in symbols:
            ret = trailing_return(symbol)
            if ret is not None:
                ranked.append((ret, symbol))
        if ranked:
            ranked.sort(key=lambda item: (-item[0], item[1]))
            target = [s for ret, s in ranked[:KEEP_TOP] if ret > GATE]
            sells = []
            for symbol in symbols:
                pos = state.positions.get(symbol)
                if pos is not None and pos.qty > 0 and symbol not in target:
                    sells.append(
                        {
                            "side": "sell",
                            "symbol": symbol,
                            "qty": pos.qty,
                            "max_slippage_bps": MAX_SLIPPAGE_BPS,
                        }
                    )
            if sells:
                pending_target = target
                orders.extend(sells)
            else:
                orders.extend(buy_orders(state, target))

    return orders[: state.hello["caps"]["max_orders_per_bar"]]


if __name__ == "__main__":
    makefun_bars.run(on_batch)
