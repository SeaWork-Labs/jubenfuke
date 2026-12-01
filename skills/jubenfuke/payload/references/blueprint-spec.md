# 四层蓝图字段规范

蓝图是本 Skill 的核心资产：一次性提取，反复套用。
原则：**记录功能，不记录表达**。蓝图里出现源材料的原句即为不合格。

---

## 层一 · 骨架层（skeleton）

| 字段 | 类型 | 说明 | 示例 |
|---|---|---|---|
| `total_scenes` | int | 总场次数 | 9 |
| `total_duration` | str | 总时长或字数 | 150 秒 / 3200 字 |
| `act_division` | list | 幕划分，每幕场号区间与时长占比 | `[{act:1, scenes:"1-3", ratio:"30%"}]` |
| `scene_table` | list | 每场一行：场号、功能标签、时长占比、情绪值 | 见下 |
| `hook_opening` | str | 开场钩子类型 | 身份错位 |
| `hook_opening_position` | str | 开场钩子落在第几秒/第几句 | 第 1 场前 3 秒 |
| `reversal_points` | list | 反转位：场号 + 反转类型 | `[{scene:5, type:"身份曝光"}]` |
| `climax_position` | str | 高潮位置（百分比） | 78% |
| `ending_hook` | str | 结尾钩子类型 | 未解答问题 |
| `scene_pairing` | str | 是否存在固定场次搭配规律 | 每两场一循环：冲突—缓解 |

`scene_table` 每行结构：

```
| 场号 | 功能标签 | 时长占比 | 情绪值(1-10) | 冲突 | 信息释放点 |
```

功能标签取值（用于"记录功能不记录表达"）：
`建立日常 / 打破平衡 / 施压升级 / 埋设伏笔 / 首次反转 / 盟友登场 / 反派加码 / 假胜利 / 至暗时刻 / 真相揭露 / 终极对决 / 收束 / 留钩`

---

## 层二 · 节奏层（rhythm）

| 字段 | 类型 | 说明 |
|---|---|---|
| `emotion_curve` | list[int] | 按场次 1–10 情绪值序列 |
| `payoff_interval` | str | 爽点/虐点平均间隔（场） |
| `info_release_map` | list | 每个关键信息在第几场释放给观众 |
| `tension_ratio` | str | 紧张场 : 舒缓场 的比例 |
| `dialogue_density` | list[int] | 每场台词句数 |
| `silence_points` | list | 留白/静默位置（场号或时间码） |
| `cliffhanger_density` | str | 每集/每幕结尾悬念强度 |
| `pacing_template` | str | 节奏公式，如 `快-快-缓-爆-缓-爆-爆-收-钩` |

节奏公式用符号串表示，`爆`=高潮/反转，`缓`=过渡/情感，`快`=信息推进。重建时按符号串铺场次。

---

## 层三 · 人物层（character）

| 字段 | 类型 | 说明 |
|---|---|---|
| `roles` | list | 功能位清单：功能位、人数、作用 |
| `relation_topology` | str | 关系网形态（三角 / 对立双核 / 群像辐射 / 单核辐射） |
| `arc_types` | list | 各功能位弧光类型 |
| `appearance_ratio` | dict | 各角色出场占比 |
| `conflict_matrix` | list | 谁与谁冲突、冲突类型、冲突场次 |
| `power_shift` | list | 力量对比在哪些场次发生逆转 |

功能位标准集合（**复刻时用功能位而非具体人物**）：
`主角 / 对手 / 助攻 / 导师 / 变数 / 情感锚点 / 群像背景`

弧光类型：
`成长型 / 堕落型 / 觉醒型 / 救赎型 / 面具剥离型 / 扁平恒定型`

---

## 层四 · 文风层（style）

**必须由 `scripts/fingerprint.py` 客观取值**，AI 只做定性补充。

| 字段 | 来源 | 说明 |
|---|---|---|
| `avg_sentence_len` | 脚本 | 平均句长（字） |
| `sentence_len_var` | 脚本 | 句长方差 |
| `dialogue_ratio` | 脚本 | 对话行数 / 总行数 |
| `colloquial_score` | 脚本 | 口语度 0–100 |
| `exclamation_density` | 脚本 | 每千字感叹号数 |
| `ellipsis_density` | 脚本 | 每千字省略号数 |
| `question_density` | 脚本 | 每千字问号数 |
| `top_words` | 脚本 | 高频词 Top 30（去停用词） |
| `pov` | AI | 视角人称 |
| `tense` | AI | 叙述时态 |
| `signature_patterns` | AI | 高频句式（短句连发 / 反问 / 排比 / 留白） |
| `address_habits` | AI | 人物间称谓习惯 |
| `taboo_words` | AI | 该文风的禁忌词/违和表达 |

---

## 蓝图文件结构（YAML）

```yaml
meta:
  name: 蓝图名
  source: 源材料标识（题材/平台/大致信息，不含原文）
  mode: A
  carrier: short
  fidelity: F3
  sample_scope: single-episode   # single-episode（单集模板，短剧默认） / full-series（整部）
  sample_note: 若源为多集合集，须注明以第 N 集为样本
  created: 2026-09-07

skeleton:
  total_scenes: 9
  total_duration: 150秒
  act_division:
    - {act: 1, scenes: "1-3", ratio: "33%"}
    - {act: 2, scenes: "4-7", ratio: "45%"}
    - {act: 3, scenes: "8-9", ratio: "22%"}
  hook_opening: 身份错位
  hook_opening_position: 第1场前3秒
  reversal_points:
    - {scene: 5, type: 身份曝光}
  climax_position: "78%"
  ending_hook: 未解答问题
  scene_table: []
  pacing_template: 快-快-缓-爆-缓-爆-爆-收-钩

rhythm:
  emotion_curve: [6,7,5,8,6,9,7,9,8]
  payoff_interval: 每1.5场
  tension_ratio: "7:2"
  dialogue_density: [12,15,8,18,10,20,14,16,6]
  silence_points: [3,8]
  pacing_note: 紧张场集中在中段与结尾

character:
  roles:
    - {slot: 主角, count: 1, function: 承载身份错位与反转}
    - {slot: 对手, count: 1, function: 施加压力并揭露真相}
  relation_topology: 对立双核
  arc_types: [面具剥离型, 扁平恒定型]
  appearance_ratio: {主角: "62%", 对手: "28%", 助攻: "10%"}
  conflict_matrix: []
  power_shift: [5, 8]

style:
  avg_sentence_len: 12.4
  sentence_len_var: 28.6
  dialogue_ratio: 0.71
  colloquial_score: 68
  exclamation_density: 8.2
  ellipsis_density: 5.1
  question_density: 6.7
  top_words: []
  pov: 第三人称限知
  signature_patterns: [短句连发, 反问]
  address_habits: 直呼其名，无敬称
  taboo_words: [书面语长句, 成语堆砌]
```

---

## 蓝图复用

- 蓝图存 `blueprints/<蓝图名>.md`（YAML 块 + 人话说明）。
- 复用时走 **R0（选模式/载体/新题材）→ R3（勾选锁定项）→ R4**，跳过 R1、R2。
- 复用次数记录在蓝图 meta 的 `reuse_count`。
- **跨题材复用是蓝图的价值所在**：同一份"身份错位 + 五场一反转"骨架，可套都市、古装、悬疑、职场任意题材。
