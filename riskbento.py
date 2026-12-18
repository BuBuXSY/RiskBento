#!/usr/bin/env python3
"""Offline scenario calculator for isolated linear USDT perpetuals."""
import argparse
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
import json
from pathlib import Path
import re
import sys

D = Decimal
BPS = D(10000)
MAX_INPUT = 1024 * 1024


def number(value, name, minimum=D(0), maximum=D("1e12"), *, positive=False):
    if type(value) not in (str, int, D):
        raise ValueError(f"{name}: enter a decimal string or number")
    if type(value) is str and not re.fullmatch(r"(?:0|[1-9][0-9]{0,12})(?:\.[0-9]{1,12})?", value):
        raise ValueError(f"{name}: enter a non-negative decimal with at most 12 decimals")
    try:
        amount = D(value)
    except InvalidOperation:
        raise ValueError(f"{name}: invalid number") from None
    if (not amount.is_finite() or amount < minimum or amount > maximum
            or amount.as_tuple().exponent < -12 or (positive and amount <= 0)):
        raise ValueError(f"{name}: invalid amount or out of range")
    return amount


def unique(pairs):
    output = {}
    for name, value in pairs:
        if name in output:
            raise ValueError("duplicate JSON field")
        output[name] = value
    return output


def reject_constant(_):
    raise ValueError("non-finite JSON number")


def decimal_string(value, precision=8):
    if value is None:
        return None
    normalized = value.quantize(D(1).scaleb(-precision), rounding=ROUND_HALF_UP)
    return format(abs(normalized) if not normalized else normalized, "f")


def pct(part, total):
    return decimal_string(part * 100 / total, 6)


def position(data, account):
    allowed = {"symbol", "side", "entry", "quantity", "leverage", "stop", "target",
               "entry_fee_bps", "exit_fee_bps", "slippage_bps", "funding_cost_usdt"}
    required = {"symbol", "side", "entry", "quantity", "leverage", "stop", "entry_fee_bps",
                "exit_fee_bps", "slippage_bps"}
    if not isinstance(data, dict) or required - data.keys() or data.keys() - allowed:
        raise ValueError("position fields do not match the documented schema")
    symbol = data["symbol"]
    if not isinstance(symbol, str) or not re.fullmatch(r"[A-Z0-9]{1,24}-USDT-SWAP", symbol):
        raise ValueError("symbol must be BASE-USDT-SWAP")
    side = data["side"]
    if side not in ("long", "short"):
        raise ValueError("side must be long or short")
    sign = D(1) if side == "long" else D(-1)
    entry = number(data["entry"], "entry", positive=True)
    stop = number(data["stop"], "stop", positive=True)
    qty = number(data["quantity"], "quantity", positive=True)
    lev = number(data["leverage"], "leverage", D(1), D(100))
    entry_fee_rate = number(data["entry_fee_bps"], "entry_fee_bps", maximum=D(1000)) / BPS
    exit_fee_rate = number(data["exit_fee_bps"], "exit_fee_bps", maximum=D(1000)) / BPS
    adverse_exit = number(data["slippage_bps"], "slippage_bps", maximum=D(5000)) / BPS
    funding = number(data.get("funding_cost_usdt", 0), "funding_cost_usdt")
    if (entry - stop) * sign <= 0:
        raise ValueError("stop must be below long entry or above short entry")
    notional = entry * qty
    entry_fee = notional * entry_fee_rate

    def exit_at(requested):
        fill = requested * (1 - sign * adverse_exit)
        exit_fee = fill * qty * exit_fee_rate
        net = (fill - entry) * qty * sign - entry_fee - exit_fee - funding
        return fill, exit_fee, net

    fill, exit_fee, loss_net = exit_at(stop)
    loss = -loss_net
    row = {"symbol": symbol, "side": side, "base_quantity": decimal_string(qty, 12),
           "entry_notional_usdt": decimal_string(notional),
           "illustrative_initial_margin_usdt": decimal_string(notional / lev),
           "entry_fee_usdt": decimal_string(entry_fee),
           "funding_cost_usdt": decimal_string(funding),
           "stop_trigger_price": decimal_string(stop, 12),
           "stop_fill_price_scenario": decimal_string(fill, 12),
           "stop_exit_fee_usdt": decimal_string(exit_fee),
           "stop_loss_usdt": decimal_string(loss),
           "stop_loss_pct_account_equity": pct(loss, account)}
    if "target" in data:
        target = number(data["target"], "target", positive=True)
        if (target - entry) * sign <= 0:
            raise ValueError("target must be above long entry or below short entry")
        target_fill, target_fee, target_net = exit_at(target)
        row["target"] = {"target_price": decimal_string(target, 12),
                         "fill_price_scenario": decimal_string(target_fill, 12),
                         "exit_fee_usdt": decimal_string(target_fee),
                         "net_pnl_usdt": decimal_string(target_net),
                         "net_reward_to_risk": decimal_string(target_net / loss, 6)}
    return row, loss


def calculate(data):
    if not isinstance(data, dict) or set(data) != {"account_equity_usdt", "positions"}:
        raise ValueError("input requires account_equity_usdt and positions")
    account = number(data["account_equity_usdt"], "account_equity_usdt", positive=True)
    positions = data["positions"]
    if not isinstance(positions, list) or not 1 <= len(positions) <= 100:
        raise ValueError("positions must be an array of 1 to 100 positions")
    results = [position(item, account) for item in positions]
    totals = {side: {} for side in ("long", "short")}
    for row, loss in results:
        if row["symbol"] in ("BTC-USDT-SWAP", "ETH-USDT-SWAP"):
            group = totals[row["side"]]
            group[row["symbol"]] = group.get(row["symbol"], D(0)) + loss
    groups = []
    for side, group in totals.items():
        if len(group) == 2:
            together = sum(group.values(), D(0))
            groups.append({"side": side, "symbols": sorted(group), "simultaneous_stop_loss_usdt": decimal_string(together),
                           "simultaneous_stop_loss_pct_account_equity": pct(together, account)})
    total = sum((loss for _, loss in results), D(0))
    return {"schema_version": 1, "account_equity_usdt": decimal_string(account),
            "positions": [row for row, _ in results], "same_side_btc_eth": groups,
            "all_positions_stop_loss_usdt": decimal_string(total),
            "all_positions_stop_loss_pct_account_equity": pct(total, account),
            "execution_guaranteed": False, "liquidation_estimated": False}


def size_for_budget(data):
    if not isinstance(data, dict) or set(data) != {
        "account_equity_usdt", "risk_budget_pct", "quantity_step", "position"
    }:
        raise ValueError("sizing requires equity, risk_budget_pct, quantity_step and one position")
    account = number(data["account_equity_usdt"], "account_equity_usdt", positive=True)
    risk_pct = number(data["risk_budget_pct"], "risk_budget_pct", maximum=D(100), positive=True)
    step = number(data["quantity_step"], "quantity_step", positive=True)
    template = data["position"]
    if not isinstance(template, dict) or "quantity" in template:
        raise ValueError("do not provide a position quantity in sizing mode")
    fixed_funding = number(template.get("funding_cost_usdt", 0), "funding_cost_usdt")
    _, loss_per_unit = position(dict(template, quantity=1, funding_cost_usdt=0), account)
    budget = account * risk_pct / 100
    available = max(D(0), budget - fixed_funding)
    cap = D("1e12")
    # All operands have finite decimal representations. Compare exact incremental loss.
    count_budget = available // (loss_per_unit * step)
    count_limit = cap // step
    quantity = min(count_budget, count_limit) * step
    row, loss = position(dict(template, quantity=quantity), account) if quantity else (None, D(0))
    return {
        "schema_version": 1, "mode": "illustrative_risk_budget",
        "account_equity_usdt": decimal_string(account, 12),
        "risk_budget_pct": decimal_string(risk_pct, 12),
        "risk_budget_usdt": decimal_string(budget, 12),
        "quantity_step_base": decimal_string(step, 12),
        "quantity_from_risk_budget_base": decimal_string(quantity, 12),
        "limited_by_numeric_model_cap": count_budget > count_limit,
        "modeled_stop_loss_usdt": decimal_string(loss, 12),
        "risk_budget_remaining_usdt": decimal_string(budget - loss, 12),
        "position": row, "exchange_limits_verified": False,
        "execution_guaranteed": False, "liquidation_estimated": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", help="local JSON file path")
    parser.add_argument("--size", action="store_true", help="calculate size from a local risk budget")
    args = parser.parse_args(argv)
    try:
        with Path(args.scenario).open("rb") as source:
            raw = source.read(MAX_INPUT + 1)
        if len(raw) > MAX_INPUT:
            raise ValueError("scenario exceeds 1 MiB")
        data = json.loads(raw, parse_float=D, parse_constant=reject_constant, object_pairs_hook=unique)
        with localcontext() as ctx:
            ctx.prec = 80
            report = size_for_budget(data) if args.size else calculate(data)
    except OSError:
        print("RiskBento: could not read the scenario", file=sys.stderr)
        return 2
    except (json.JSONDecodeError, UnicodeError, RecursionError):
        print("RiskBento: invalid JSON scenario", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"RiskBento: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
