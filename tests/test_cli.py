import json
from decimal import Decimal as D
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def cli(scenario):
    return subprocess.run([sys.executable, str(ROOT / "riskbento.py"), str(scenario)],
                          capture_output=True, text=True, cwd=ROOT)


def scenario(data):
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "case.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return cli(path)


def base():
    return {"account_equity_usdt": "1000", "positions": [{
        "symbol": "BTC-USDT-SWAP", "side": "short", "entry": "100", "quantity": "2",
        "leverage": "10", "stop": "105", "target": "95", "slippage_bps": "100",
        "entry_fee_bps": "10", "exit_fee_bps": "20", "funding_cost_usdt": "0.3"}]}


class TestCLI(unittest.TestCase):
    def test_example_and_same_side_cluster(self):
        r = cli("examples/positions.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)
        self.assertEqual(o["same_side_btc_eth"][0]["symbols"], ["BTC-USDT-SWAP", "ETH-USDT-SWAP"])
        self.assertEqual(D(o["all_positions_stop_loss_usdt"]), D("21.96951"))
        self.assertEqual(D(o["all_positions_stop_loss_pct_account_equity"]), D("2.196951"))

    def test_short_fills_and_costs(self):
        r = scenario(base())
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)["positions"][0]
        self.assertEqual(D(o["stop_fill_price_scenario"]), D("106.05"))
        self.assertEqual(D(o["stop_loss_usdt"]), D("13.0242"))
        self.assertEqual(D(o["target"]["net_pnl_usdt"]), D("7.2162"))
        self.assertEqual(D(o["illustrative_initial_margin_usdt"]), D("20"))

    def test_reject_invalid_stop(self):
        data = base()
        data["positions"][0]["stop"] = "99"
        self.assertEqual(scenario(data).returncode, 2)

    def test_invalid_equity_and_schema(self):
        for bad in ("0", "NaN", True, "1e10"):
            data = base()
            data["account_equity_usdt"] = bad
            with self.subTest(bad=bad):
                self.assertEqual(scenario(data).returncode, 2)

    def test_opposite_sides_not_clustered(self):
        data = base()
        data["positions"].append(dict(data["positions"][0], symbol="ETH-USDT-SWAP", side="long", stop="95", target="105"))
        r = scenario(data)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["same_side_btc_eth"], [])
