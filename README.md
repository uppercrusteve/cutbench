# cutbench

砍东西最省事的办法是拍脑袋，最贵的办法是砍错。这个工具要求每一次「砍」都带对照 eval：
每条规则要能在保留样本上证明自己没误杀，还要能独立砍掉至少一条本该砍的条目。撑不住就降级、就删。

## 做什么

读一个 pack（条目 + 期望裁定 + 规则 + 罚分），跑三件事：

1. **全量账本**：命中、误报、漏砍、误杀，出精确率/召回/误报率。
2. **逐规则消融**：把每条规则单独摘掉重跑。摘掉后有 drop 条目翻回 keep 的，记为 `unique`——这条规则有独立依据。
   摘不掉任何东西的判 `redundant`（别人已经在干同一件事），一次都没命的判 `unproven`（白占位置）。
3. **过闸**：`unproven`、误报超预算、整体误报率超预算、有该砍没砍掉的，一律失败。

判据的分级，恰好是「砍」这个动作最容易糊弄的三处：**说不出为什么砍、砍重复了、砍歪了**。
上游把「用对照和误报说话」当成方法写在流程里，这里把它做成机器可跑的账本——规则表是数据，
消融是自动的，结论不靠自述。

## 怎么跑

只要标准库，Python 3.10+。

```bash
python -m cutbench run packs/good.json          # 账本，通过退出 0
python -m cutbench run packs/loose.json         # 有问题退出 1
python -m cutbench run packs/loose.json --strict # redundant 也算问题
python -m cutbench run packs/good.json --rule R-license  # 看某条规则靠谁撑着
python -m cutbench run packs/loose.json --json
python -m unittest discover -s . -t .           # 37 例
```

退出码：`0` 通过 / `1` 账本有问题 / `2` pack 读不了。

### pack 长什么样

```json
{
  "name": "good-cull",
  "threshold": 50,
  "fp_budget": 0.0,
  "entries": [
    {"id": "e1", "expect": "drop", "signals": {"stars": 800, "license": "none"}, "why": "无许可"},
    {"id": "e4", "expect": "keep", "signals": {"stars": 90, "license": "MIT"}, "why": "合规"}
  ],
  "rules": [
    {"id": "R-license", "penalty": 60,
     "when": [{"field": "license", "op": "in", "value": ["none", "GPL-3.0"]}]}
  ]
}
```

条件支持 `eq ne in nin lt lte gt gte contains matches exists missing`，同一条规则的多个条件是「与」。
`expect` 只有 `keep`/`drop`，两类都必须有——没有 keep 就算不出误报，没有 drop 就没什么可砍。

`fp_budget` 是规则级误报配额（默认 0），pack 级另有整体误报率配额（默认 0.05）。
给某条规则调高配额要在 pack 里显式写，别偷偷放过。

## 上游

`garrytan/gstack`（MIT）：把「先挑战方案、砍掉站不住的」做成流程，并且公开误报统计。这里借它的立场
（判据要带对照与误报率），不借代码。详见 `upstream.md`。

## 许可

MIT，全文见 `LICENSE`。上游 MIT，思路级借鉴，无代码副本，故不附上游 LICENSE。

## 原创

上游在**人的流程**里要求对照 eval 与误报统计；这里往前一步，把它做成**机器判定**：
规则级消融算出 `unique`，据此把规则判成 backed / redundant / unproven / noisy，
再按配额硬拦——砍的理由必须是一条能重跑的记录，不是一段说明文字。

## 已知边界

- 规则是「与」条件、独立计分，表达不了「A 且非 B 才砍」这种组合语义；需要时得拆规则。
- 消融只做「单独摘一条」，不做组合消融，两条互相掩护的规则会双双判 redundant，实际可能都该留。
- pack 的期望裁定是人手标的，标歪了账本只会更自信，不会自动纠正。
- 阈值与罚分是线性加总，没有概率意义；`50` 只是缺省值。
