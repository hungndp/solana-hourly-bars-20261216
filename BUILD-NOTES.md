# Build notes

Competition: `u-kestrel-forge-free-solana-hourly-51dd9972` (free, 72h forward
Solana hourly bars, net PnL, must beat buy-and-hold; guardrails: >= 8 trades,
max drawdown <= 25%). Capital 10,000 USDC, 7 symbols, 25% max weight,
10 bps fee + 5 bps slippage + pool-depth impact, 1-bar latency.

## Strategy

Equal-weight buy of all priced symbols on the first tradable batch, then
every 12 bars rank by trailing return over up to 24 bars, keep the top six
with a positive trailing return, sell the rest, and (one batch later, once
sell proceeds land) top targets up toward 24% of equity. Top-ups under 1%
of equity are skipped as fee churn. Deterministic, no clock/env/random.

## How parameters were chosen (stress first, dev second)

Variants (top 4/5/6, lookback 12/18/24, rebalance 6/12, gate
-1%/-0.5%/0, weight 20%/24%, top-up on/off) were scored by paired excess
over buy-and-hold on: rolling 72h windows of the dev set (starts every 4h),
and 200 joint block-bootstrap (6h blocks) 72h paths in each of three
regimes — raw dev drift, drift-neutral, and drift-flipped (rising). The
execution model in the simulator (next-open fills, fee/slippage/impact,
flatten at last close) reproduced the kit grader's dev score exactly.

Chosen (top6 / L24 / 12h / gate 0 / 24%): median excess vs buy-and-hold
+47 USDC rolling-72h (win 53%), +20 raw bootstrap (53%), -49 drift-neutral
(34%), -79 rising (26%). The tighter top5/gate -0.5% variant scored worse
on dev (-682.24) and on paired stress; faster rotation and fast re-entry
whipsawed badly under stress. Honest read: this is a downside-leaning
tilt on buy-and-hold — it should beat the baseline in falling/flat-to-down
windows and lag it in a strong rise, where cash drag costs more than the
rotation earns.

## Local grading (exact)

Docker driver first, per kit RULES.txt — failed on this machine:
`makefun grade-local: sandbox: docker is not runnable: spawnSync docker ENOENT`.

Process driver next — failed as-is: no `python3.13` on PATH (machine has
Python 3.12.3). Workaround used: a `python3.13` symlink to the system
Python 3.12 in a scratch dir prepended to PATH (bot is stdlib-only and
3.12/3.13 compatible; the server runs pinned Python 3.13.17 in docker).

Command (from the competition directory):

    PATH=/tmp/pybin:$PATH node kit/u-kestrel-forge-free-solana-hourly-51dd9972-kit/cli/makefun.mjs grade-local --kit kit/u-kestrel-forge-free-solana-hourly-51dd9972-kit --bot entry --worktree --driver process

Result (final version, two executions reproduced byte for byte):

- net PnL -626.535707 USDC (return -0.062653570, 90% interval
  -849.515421 .. -407.826173 USDC)
- 38 trades over 7 symbols, max drawdown 0.063252852, exposure 0.406,
  sharpe -0.154, 0 rejected; fees 56.562679 USDC
- at 2x fees: net PnL -682.019939 USDC
- guardrails met (trades ok, symbols ok, drawdown ok)
- action_log_sha256 07302d31792c9591c5cdacdcdaacfdc5121efdbeba24b1dd807583e1590261a9

Buy-and-hold baseline, same command with `--bot .../baselines/buy-and-hold`:
net PnL -869.338396 USDC, 7 trades, max drawdown 0.109183089, at 2x fees
-887.597637 USDC. So on the (falling) dev window this entry beats the
baseline it must beat by +242.80 USDC, with roughly half the drawdown.

Note: the process-driver result_sha256 cannot equal the server's (grader
Node version + no docker image digest); the score itself is the dev score.
