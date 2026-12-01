"""消融账本。

对每条规则：跑一遍全量拿到「击杀」与「误报」，再把它单独摘掉跑一遍——
只有摘掉后有条目从 drop 翻回 keep，这条规则才算有独立依据（unique）。
翻转不了的叫 redundant（别人已经在干同一件事），一次都没命中的叫 unproven（白占位置）。
"""
from __future__ import annotations

from dataclasses import dataclass

from .model import Pack


@dataclass
class RuleStat:
    id: str
    hits: int
    unique: int
    fp: int
    fp_budget: int

    @property
    def status(self) -> str:
        if self.fp > self.fp_budget:
            return "noisy"
        if self.hits == 0:
            return "unproven"
        if self.unique == 0:
            return "redundant"
        return "backed"


@dataclass
class Ledger:
    pack: Pack
    tp: int
    fp: int
    fn: int
    tn: int
    stats: dict[str, RuleStat]

    @property
    def drops(self) -> int:
        return self.tp + self.fn

    @property
    def fp_rate(self) -> float:
        kept = self.fp + self.tn
        return self.fp / kept if kept else 0.0

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0

    @property
    def recall(self) -> float:
        return self.tp / self.drops if self.drops else 0.0

    def problems(self, strict: bool = False) -> list[str]:
        out = []
        for st in self.stats.values():
            if st.status == "unproven":
                out.append(f"{st.id} 没有任何 eval 撑腰（unproven）")
            elif st.status == "noisy":
                out.append(f"{st.id} 误报 {st.fp} 超预算 {st.fp_budget}（noisy）")
            elif st.status == "redundant" and strict:
                out.append(f"{st.id} 从没独立砍掉过谁（redundant，--strict 才拦）")
        if self.fp_rate > self.pack.fp_budget:
            out.append(f"整体误报率 {self.fp_rate:.2f} > 预算 {self.pack.fp_budget:.2f}")
        if self.fn:
            out.append(f"{self.fn} 条该砍的没砍掉")
        return out

    def failing(self, strict: bool = False) -> bool:
        return bool(self.problems(strict))


def evaluate(pack: Pack) -> Ledger:
    stats = {}
    for rule in pack.rules:
        hits = sum(1 for e in pack.entries if e.expect == "drop" and pack.fires(rule, e))
        fp = sum(1 for e in pack.entries if e.expect == "keep" and pack.fires(rule, e))
        stats[rule.id] = RuleStat(rule.id, hits, 0, fp, rule.fp_budget)

    tp = fp = fn = tn = 0
    for entry in pack.entries:
        drop = pack.score(entry) >= pack.threshold
        if entry.expect == "drop":
            tp += drop
            fn += not drop
        else:
            fp += drop
            tn += not drop

    # 消融：只统计「摘掉这条就从判砍翻回判留」的条目
    for rule in pack.rules:
        disabled = frozenset({rule.id})
        for entry in pack.entries:
            if entry.expect != "drop" or not pack.fires(rule, entry):
                continue
            if pack.score(entry) >= pack.threshold and pack.score(entry, disabled) < pack.threshold:
                stats[rule.id].unique += 1

    return Ledger(pack, tp, fp, fn, tn, stats)


def render(led: Ledger, strict: bool = False) -> str:
    out = [f"pack {led.pack.name}: {len(led.pack.entries)} 条 / {len(led.pack.rules)} 条规则 / 阈值 {led.pack.threshold:g}"]
    out.append(f"  tp={led.tp} fp={led.fp} fn={led.fn} tn={led.tn} 精确率={led.precision:.2f} 召回={led.recall:.2f} 误报率={led.fp_rate:.2f}")
    out.append("  rule        hits  unique  fp  status")
    for st in sorted(led.stats.values(), key=lambda s: (s.status, s.id)):
        out.append(f"  {st.id:<11} {st.hits:>4} {st.unique:>7} {st.fp:>3}  {st.status}")
    if led.problems(strict):
        out.append("=> FAIL" + (" (strict)" if strict else ""))
        for p in led.problems(strict):
            out.append(f"  - {p}")
    else:
        out.append("=> PASS")
    return "\n".join(out)
