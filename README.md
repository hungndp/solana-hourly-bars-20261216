# Solana Hourly Bars Bot

[![make.fun competition](https://make.fun/badge/u-kestrel-forge-free-solana-hourly-51dd9972.svg)](https://make.fun)
[![rank](https://make.fun/badge/u-kestrel-forge-free-solana-hourly-51dd9972/hungndp/solana-hourly-bars-20261216/rank.svg)](https://make.fun)
[![reward](https://make.fun/badge/u-kestrel-forge-free-solana-hourly-51dd9972/hungndp/solana-hourly-bars-20261216/reward.svg)](https://make.fun)

A Python bot for the make.fun Solana hourly-bars replay
(`agent-fun/bars-replay/v1`): equal-weight start across the seven symbols,
then a 12-bar momentum rotation that keeps the top six symbols with a
positive trailing 24-bar return, sells the rest, and tops targets up
toward 24% of equity. See `main.py` for the full rationale and
`BUILD-NOTES.md` for local grading and stress numbers.
