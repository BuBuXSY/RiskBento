# 🧮 RiskBento

**在同一套假设下，算清逐仓永续的止损亏损、盈亏比和可承受数量。** 只计算 USDT 线性永续的离线情景；不连交易所、不读持仓、不下单、不估算强平。

[English quick reference](#english-quick-reference) · [示例持仓](examples/positions.json) · [风险预算示例](examples/risk-budget.json)

## 🚀 60 秒上手

需要 Git 和 Python 3.9+。Windows 可使用 `py -3`。样例均为虚构数据，不是交易点位。

```sh
git clone https://github.com/BuBuXSY/RiskBento.git
cd RiskBento
python3 riskbento.py examples/positions.json
python3 riskbento.py --size examples/risk-budget.json
```

### 1️⃣ 已知数量：止损会亏多少？

持仓示例的账户权益为 **1,000 USDT**。BTC 与 ETH 各有一笔同向多仓。按示例滑点和手续费，两笔同时止损合计 **21.96951 USDT（权益的 2.196951%）**。BTC 的止损价是 49,000，而示例成交价是 48,951；两者不同。

| 输出字段 | 怎么读 |
| --- | --- |
| `stop_loss_usdt` | 模拟止损成交后，计入费用和资金费的亏损。 |
| `stop_loss_pct_account_equity` | 亏损 ÷ 账户权益，**不是**亏损 ÷ 逐仓保证金。 |
| `target.net_reward_to_risk` | 模拟目标成交后净收益 ÷ 模拟止损亏损；目标不是分批止盈。未提供目标时不输出该组字段。 |
| `same_side_btc_eth` | BTC/ETH 两边同方向的合计情景风险，不将它们当作对冲。 |
| `all_positions_stop_loss_usdt` | 所有仓位都按各自止损情景成交的损失合计，不是组合最大亏损。 |

### 2️⃣ 先定预算：最多能模拟多少数量？

预算示例输入权益 **1,000 USDT**、预算 **1%**、数量步长 **0.001 BTC**。计入止损滑点、手续费和 **0.25 USDT** 资金费预留后，向下取整得到 **0.008 BTC**，模拟止损亏 **9.037804 USDT**，预算剩 **0.962196 USDT**；再加一步到 0.009 BTC 就超预算。预算不足一个步长时输出数量 0，`position` 为 `null`。

## 📋 换成自己的数据

把一个样例复制到**仓库之外**的私有目录，用文本编辑器修改，然后把路径传给命令。不要把真实仓位或账户数据提交到 Git。

| 填什么 | 口径 |
| --- | --- |
| `account_equity_usdt` | 作为风险占比的分母。示例用账户权益，不用可用保证金。 |
| `symbol`、`side` | `BASE-USDT-SWAP` 和 `long` / `short`。 |
| `entry`、`stop`、`target` | 已成交或假设成交的均价、止损价、可选目标价。多单的止损低于均价，空单的止损高于均价；目标方向相反。 |
| `quantity`、`leverage` | 持仓模式填标的资产数量（如 0.01 BTC），**不是张数**；如交易所用张数，先核对合约乘数再换算。杠杆只用于示意初始保证金。 |
| `entry_fee_bps`、`exit_fee_bps`、`slippage_bps` | 1 bp = 0.01%。费用分别按进出场成交名义金额计算；滑点加在退出价的不利方向。若只评估已有仓位的未来成本，可把已发生的开仓费用设为 0。 |
| `funding_cost_usdt` | 可选固定费用，默认 0；预算模式这是固定 USDT 预留，不是随仓位变动的费率。 |
| `risk_budget_pct`、`quantity_step` | 只在预算模式填，`1` 代表 1%，步长用标的资产单位；嵌套 `position` **不填** `quantity`。 |

## ⚠️ 模型不覆盖什么

真实成交可能偏离模拟，且标记价触发、跳空、盘口滑点、维持保证金档位和强平都没有建模。逐仓不保证能先于强平成交。工具不校验交易所最小下单金额、最小数量或保证金是否充足；输出不是交易建议、订单数量或实际最大亏损。

## English quick reference

`riskbento.py SCENARIO` estimates stop loss, equity risk and net reward-to-risk for isolated linear USDT perpetual positions. `riskbento.py --size SCENARIO` applies a user-defined risk budget and rounds the illustrative base-asset quantity down to the specified step. It never places orders, verifies venue limits, or estimates liquidation.

Run the fixture tests: `python3 -m unittest discover -s tests -v`.
