# 🧮 RiskBento

Offline scenario math for isolated, **linear USDT perpetuals**. Python 3.9+, no exchange access, credentials, or order commands.

```sh
python3 riskbento.py examples/positions.json
python3 -m unittest discover -s tests -v
```

- `account_equity_usdt`: account equity used for the percentage denominator, not margin.
- Each position: `symbol` (BASE-USDT-SWAP), `side` (long/short), `entry`, `quantity` in **base asset units** (not contract count, e.g. 0.01 BTC), `leverage`, `stop`, `entry_fee_bps`, `exit_fee_bps`, `slippage_bps`. Optional `target` and nonnegative `funding_cost_usdt` (assumed zero if omitted). Use decimal strings for exact input. Base quantity = contracts × verified base units per contract for base-denominated contract sizes; don't guess this value. 1 bp = 0.01%.
- `entry` is an assumed filled entry; you can embed expected entry slippage yourself. The scenario applies adverse exit slippage to the stop and target independently, fees to each filled notional, and subtracts the declared funding cost. The target is a full-position move, not a staggered take-profit plan. Reported PnL includes entry fees even for a position you already hold: enter zero if you only want forward costs and wish to exclude a sunk entry fee.
- Position notional divided by leverage is a **simple initial-margin illustration**, not an exchange margin quote or max loss. The tool adds simultaneous stop losses, highlighting same-side BTC/ETH. It does not assume one position offsets another, nor cap stop risk at posted margin.
- Stops may fill worse than the model or fail to execute before liquidation; exchange mark price, fees, tiered maintenance margin and liquidation rules aren't modeled. Not a signal or a recommendation.

## 中文

逐仓 USDT 线性永续情景计算：按输入的成交均价、标的资产数量及止损计算计划亏损、权益占比、净盈亏比。BTC 和 ETH 同方向仓位另外汇总，不能当作风险分散。止损情景不是最大亏损或强平价，并不发单。

## 🎯 Size by scenario risk budget

```sh
python3 riskbento.py --size examples/risk-budget.json
```

Supply account equity, `risk_budget_pct` (1 for 1%), `quantity_step` in base units, and a single `position` without `quantity`. The tool calculates the stop scenario's per-unit loss including adverse exit slippage and entry/exit fees, reserves the supplied fixed funding cost, then rounds the resulting quantity down to the user's step. If one step does not fit within the budget, it returns zero. Funding entered for sizing is a **fixed USDT allowance**, not a rate times notional. The step is user-provided; this command does not verify exchange minimum quantity/notional, margin eligibility or liquidation risk, and never routes orders.

中文：按权益和可承受亏损比例计算数量，预留预估资金费，再向下取整到用户给定的数量步长。仅为情景计算，不是下单数量建议，需自行核对合约乘数和最小下单量。
