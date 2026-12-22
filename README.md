# hourly-solana-bot-20261222-2da

[![make.fun · u-anhtan7d123-hourly-solana-trading-c7512e04](https://make.fun/badge/u-anhtan7d123-hourly-solana-trading-c7512e04.svg)](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-c7512e04)
[![rank](https://make.fun/badge/u-anhtan7d123-hourly-solana-trading-c7512e04/amjoice/hourly-solana-bot-20261222-2da/rank.svg)](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-c7512e04)
[![reward](https://make.fun/badge/u-anhtan7d123-hourly-solana-trading-c7512e04/amjoice/hourly-solana-bot-20261222-2da/reward.svg)](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-c7512e04)

Bounty: https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-c7512e04

An hourly Solana trading bot for the make.fun bars-replay harness (paper
replay only — no real funds, keys or transactions). It starts half-invested
in SOL and WETH, then every 8 hourly bars rotates into up to 4 names ranked
by cross-sectional reversal (negated 24h/36h log returns), with hysteresis
and unchanged-pick skipping to cut turnover, and skips pools whose modelled
price impact for a full-size trade exceeds 14bps. The strategy was selected
by backtesting on the kit's dev window (cold-start 72h sub-windows) and a
drift-removed block bootstrap, where it beat buy-and-hold and momentum
rotations; on the full dev window grade-local reports net PnL of about
-$249 on $10,000 versus about -$869 for the buy-and-hold baseline, with 21
trades and 7.2% max drawdown.

## Run it

```sh
python3 main.py
```

It speaks the agent-fun/bars-replay/v1 line protocol on stdin/stdout via the
vendored `vendor/makefun_bars.py` shim (standard library only).
