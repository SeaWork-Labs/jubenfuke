# 蓝图模板

复制本文件填 `01-blueprint.md`。**记录功能，不记录表达**——出现源材料原句即为不合格。

---

```yaml
meta:
  name:
  source:              # 源材料类型与大致题材，不含原文，如"都市逆袭题材短剧"
  mode: A              # A/B/C/D
  carrier: short       # short/long/voice/general
  fidelity: F3         # F1-F4
  sample_scope: single-episode   # single-episode（单集模板，短剧默认）/ full-series（整部）
  sample_note:         # 多集素材须注明以第 N 集为样本
  created:
  reuse_count: 0

skeleton:
  total_scenes:
  total_duration:
  act_division:
    - {act: 1, scenes: "", ratio: ""}
  hook_opening:
  hook_opening_position:
  reversal_points:
    - {scene: , type: }
  climax_position:
  ending_hook:
  scene_pairing:
  pacing_template:     # 如 快-快-缓-爆-缓-爆-爆-收-钩

rhythm:
  emotion_curve: []    # 按场次 1-10
  payoff_interval:
  tension_ratio:
  dialogue_density: []
  silence_points: []
  pacing_note:

character:
  roles:
    - {slot: , count: , function: }
  relation_topology:
  arc_types: []
  appearance_ratio: {}
  conflict_matrix: []
  power_shift: []

style:
  avg_sentence_len:
  sentence_len_var:
  dialogue_ratio:
  colloquial_score:
  exclamation_density:
  ellipsis_density:
  question_density:
  top_words: []
  pov:
  signature_patterns: []
  address_habits:
  taboo_words: []
```

---

## 场次表（skeleton.scene_table 展开）

| 场号 | 功能标签 | 时长占比 | 情绪值(1-10) | 冲突 | 信息释放点 |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |

功能标签取值：`建立日常 / 打破平衡 / 施压升级 / 埋设伏笔 / 首次反转 / 盟友登场 / 反派加码 / 假胜利 / 至暗时刻 / 真相揭露 / 终极对决 / 收束 / 留钩`

---

## 人话说明（YAML 之下必填）

**这部片子为什么成立**（3–5 句，讲清结构上的关键设计）：

**最值得复用的三个点**：
1.
2.
3.

**不适合复用的点**（源材料特有的、换个题材会失效的）：

---

## 自检

- [ ] 全文无源材料原句
- [ ] 每条读起来是"结构说明"而非"剧情梗概"
- [ ] 四层字段均已填写（不适用的写"不适用"并注明原因）
- [ ] 文风层数值来自 `fingerprint.py`，非估算
