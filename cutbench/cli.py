"""命令行入口。退出码 0 通过 / 1 账本有问题 / 2 pack 读不了。"""
from __future__ import annotations

import argparse
import json
import sys

from . import ablate, model

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass


def _load(path: str) -> model.Pack | None:
    try:
        return model.load(path)
    except (OSError, model.PackError) as exc:
        print(f"pack 读不了: {exc}", file=sys.stderr)
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cutbench", description="给「砍」配对照 eval：逐规则消融与误报账本")
    sub = ap.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="跑账本并过闸")
    run.add_argument("pack")
    run.add_argument("--json", action="store_true")
    run.add_argument("--rule", help="只展开某条规则的消融明细")
    run.add_argument("--strict", action="store_true", help="redundant 也拦")

    args = ap.parse_args(argv)
    pack = _load(args.pack)
    if pack is None:
        return 2

    led = ablate.evaluate(pack)

    if args.rule:
        rule = next((r for r in pack.rules if r.id == args.rule), None)
        if rule is None:
            print(f"没有规则 {args.rule}", file=sys.stderr)
            return 2
        print(f"{rule.id} 罚分 {rule.penalty:g} 预算 {rule.fp_budget} status={led.stats[rule.id].status}")
        for e in pack.entries:
            if not pack.fires(rule, e):
                continue
            disabled = frozenset({rule.id})
            flips = pack.score(e) >= pack.threshold > pack.score(e, disabled)
            print(f"  {e.id:<10} expect={e.expect:<5} 单独靠它才砍掉={'是' if flips else '否'}  {e.why}")
        return 0 if not led.failing(args.strict) else 1

    if args.json:
        print(json.dumps({
            "pack": pack.name, "failing": led.failing(args.strict),
            "tp": led.tp, "fp": led.fp, "fn": led.fn, "tn": led.tn,
            "fp_rate": round(led.fp_rate, 3), "precision": round(led.precision, 3),
            "recall": round(led.recall, 3),
            "rules": [vars(s) | {"status": s.status} for s in led.stats.values()],
            "problems": led.problems(args.strict),
        }, ensure_ascii=False, indent=2))
    else:
        print(ablate.render(led, args.strict))
    return 1 if led.failing(args.strict) else 0
