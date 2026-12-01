"""pack 的读写与校验。

一个 pack 是一次「砍」的完整凭据：候选条目带期望裁定，规则带罚分。
校验从严——字段缺失、运算符不认识、期望值非法，都当场报错，不让脏数据混进消融。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

VERDICTS = ("keep", "drop")
OPS = ("eq", "ne", "in", "nin", "lt", "lte", "gt", "gte", "contains", "matches", "exists", "missing")
DEFAULT_THRESHOLD = 50


class PackError(ValueError):
    pass


@dataclass(frozen=True)
class Condition:
    field: str
    op: str
    value: object = None

    def test(self, entry: dict) -> bool:
        if self.op == "exists":
            return self.field in entry
        if self.op == "missing":
            return self.field not in entry
        if self.field not in entry:
            return False
        got = entry[self.field]
        v = self.value
        if self.op == "eq":
            return got == v
        if self.op == "ne":
            return got != v
        if self.op == "in":
            return got in v
        if self.op == "nin":
            return got not in v
        if self.op == "lt":
            return got < v
        if self.op == "lte":
            return got <= v
        if self.op == "gt":
            return got > v
        if self.op == "gte":
            return got >= v
        if self.op == "contains":
            return v in got
        if self.op == "matches":
            return bool(re.search(str(v), str(got)))
        raise PackError(f"运算符不认识: {self.op}")


@dataclass(frozen=True)
class Rule:
    id: str
    penalty: float
    conditions: tuple[Condition, ...]
    fp_budget: int = 0
    note: str = ""

    def test(self, entry: dict) -> bool:
        return all(c.test(entry) for c in self.conditions)


@dataclass(frozen=True)
class Entry:
    id: str
    expect: str
    signals: dict
    why: str = ""


@dataclass
class Pack:
    name: str
    entries: list[Entry]
    rules: list[Rule]
    threshold: float = DEFAULT_THRESHOLD
    fp_budget: float = 0.05

    def score(self, entry: Entry, disabled: frozenset[str] = frozenset()) -> float:
        return sum(r.penalty for r in self.rules if r.id not in disabled and r.test(entry.signals))

    def fires(self, rule: Rule, entry: Entry) -> bool:
        return rule.test(entry.signals)


def _cond(raw, where: str) -> Condition:
    if not isinstance(raw, dict):
        raise PackError(f"{where}: 条件得是对象")
    field = raw.get("field")
    op = raw.get("op")
    if not field or op not in OPS:
        raise PackError(f"{where}: field/op 缺或 op 不认识: {raw!r}")
    if op not in ("exists", "missing") and "value" not in raw:
        raise PackError(f"{where}: op={op} 需要 value")
    return Condition(field, op, raw.get("value"))


def load(path: str) -> Pack:
    try:
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
    except json.JSONDecodeError as exc:
        raise PackError(f"{path}: 不是合法 JSON（{exc}）")
    return parse(raw, path)


def parse(raw: dict, where: str = "<pack>") -> Pack:
    if not isinstance(raw, dict):
        raise PackError(f"{where}: 顶层得是对象")
    entries = []
    for i, e in enumerate(raw.get("entries") or []):
        w = f"{where}: entries[{i}]"
        if not e.get("id"):
            raise PackError(f"{w}: 缺 id")
        if e.get("expect") not in VERDICTS:
            raise PackError(f"{w}: expect 得是 keep/drop，拿到 {e.get('expect')!r}")
        if not isinstance(e.get("signals"), dict):
            raise PackError(f"{w}: signals 得是对象")
        entries.append(Entry(str(e["id"]), e["expect"], e["signals"], str(e.get("why", ""))))
    if not entries:
        raise PackError(f"{where}: 没有条目")

    rules = []
    for i, r in enumerate(raw.get("rules") or []):
        w = f"{where}: rules[{i}]"
        if not r.get("id"):
            raise PackError(f"{w}: 缺 id")
        tried = r.get("when") or []
        if not isinstance(tried, list) or not tried:
            raise PackError(f"{w}: when 得是非空数组")
        rules.append(Rule(
            str(r["id"]), float(r.get("penalty", 10)),
            tuple(_cond(c, f"{w}.when[{j}]") for j, c in enumerate(tried)),
            int(r.get("fp_budget", 0)), str(r.get("note", "")),
        ))
    if not rules:
        raise PackError(f"{where}: 没有规则")

    ids = [e.id for e in entries] + [r.id for r in rules]
    if len(ids) != len(set(ids)):
        raise PackError(f"{where}: id 重复")

    if not any(e.expect == "keep" for e in entries):
        raise PackError(f"{where}: 没有 keep 条目，算不出误报")
    if not any(e.expect == "drop" for e in entries):
        raise PackError(f"{where}: 没有 drop 条目，什么都没得砍")

    return Pack(
        str(raw.get("name", where)), entries, rules,
        float(raw.get("threshold", DEFAULT_THRESHOLD)), float(raw.get("fp_budget", 0.05)),
    )
