# 剧本复刻工坊 script-replica-studio v1.0.0

> **纯文本版 + 前置转码**。接受 txt / md / docx / odt 输入，docx / odt 走内置前置转码，
> 纯标准库实现、零第三方依赖。
> 视频文件、视频链接、srt / vtt / ass 字幕文件、图片 / 截图均**不在支持范围内**——
> 本 Skill 是纯文本处理器，不承担音视频解析、语音转写与 OCR。

把已有作品逆向拆解为可复用蓝图，再按保真度档位重建为新剧本。

## 一句话原理

四种复刻需求（扒结构 / 扒还原 / 学文风 / 规范格式）本质上是同一条流水线上的**保真度旋钮**四个档位：

| 档位 | 含义 | 对应模式 |
|---|---|---|
| F1 | 逐字还原，只做结构化 | B 成片扒剧、D 格式复刻 |
| F2 | 保留骨架与节拍，换题材与文字 | 高仿复刻 |
| F3 | 只借幕场结构与节奏曲线 | A 结构复刻（默认） |
| F4 | 只借文风指纹，故事全新 | C 风格复刻 |

## 流程

```
R0 定档 → R1 取材解析 → R2 提取蓝图 → R3 蓝图校准
       → R4 重建生成 → R5 复刻度自检 → R6 交付
```

每阶段结束等确认再推进。R5 是核心：既评「像不像」，也查「有没有越界」。

## 目录

```
SKILL.md                    执行要点
references/
  replication-modes.md      A/B/C/D 四模式详解
  blueprint-spec.md         四层蓝图字段规范
  format-templates.md       短剧/长剧/口播/通用 四种载体模板
  fidelity-rubric.md        保真度评分表
  compliance-redline.md     复刻合规红线
  style-fingerprint.md      文风指纹提取法
  templates/                蓝图/剧本/对照表 输出模板
scripts/
  state.py                  七阶段状态机
  prepare_input.py          前置转码：docx/odt/任意编码文本 → UTF-8 纯文本
  fingerprint.py            文风指纹量化
  extract_stats.py          结构统计 + 场次识别
  similarity_check.py       雷同检测（红线，支持 --exempt 豁免）
  score_structure.py        结构吻合度半自动评分
  doctor.py                 环境体检
```

## 输入边界

| 输入 | 处理 | 说明 |
|---|---|---|
| `.txt` `.md` 等纯文本 | 直接读 | 自动探测编码：UTF-8(BOM) → UTF-8 → GB18030 → UTF-16 → Big5 |
| `.docx` | 前置转码 | `prepare_input.py` 读 `word/document.xml`，保留段落与表格 |
| `.odt` | 前置转码 | 读 `content.xml` |
| `.pdf` `.doc` `.wps` `.rtf` `.pages` | 拒绝 | 需先另存 / 复制为 txt 或 docx |
| 视频文件 / 链接 / 字幕 / 截图 | 不支持 | 无音视频与 OCR 实现，不要假装有解析能力 |

转码用法：

```bash
python scripts/prepare_input.py 源文件.docx --out 00-source.md
python scripts/prepare_input.py 源文件.txt --encoding gbk --out 00-source.md
python scripts/prepare_input.py 源文件.docx --strip-watermark --out 00-source.md
python scripts/prepare_input.py 源文件.docx --stdout          # 只看不落盘
```

若只有视频，需先自行转写成文本再进入流程（B 模式）。

## 场次识别覆盖

`extract_stats.py` 支持以下场次起始写法（中文章号自动转数字）：

`场 1` · `第1场` · `第一场` · `1. 内景` · `1、内景` · `【第一场】` ·
`场景一` · `Scene 1` · `镜头 3-1` · `1 INT. 餐厅 - 日` · `INT. 餐厅 - 日`

另支持：**「第 N 幕」**（舞台剧本单位）与 **Markdown 标题写法 `## 场景 1`**
（本 Skill 产出为 md，带 `#` 前缀时会自动剥掉再匹配）。

## 样本量要求

≥500 字且 ≥3 场。低于此值统计指标与文风指纹均不可靠，脚本会警告。

## 依赖

无。纯 Python 标准库（docx/odt 用 `zipfile` + `ElementTree` 直接读，不需要 python-docx），
3.8+，跨平台，不联网，不调用任何外部服务。

## 安全说明

- 全部脚本本地运行，不发起任何网络请求，不读取参数路径以外的文件。
- 不执行任何 shell 命令、不做 `eval`、不动态导入模块。
- 输出仅写入用户显式指定的路径（或标准输出）。
