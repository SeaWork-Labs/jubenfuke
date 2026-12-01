#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
前置转码（R1.0）：把非纯文本输入统一转成 UTF-8 纯文本，供 R1 取材解析使用。

设计原则（与全包一致）：
  - 纯标准库、零依赖：docx/odt 本质是 zip + xml，用 zipfile + ElementTree 直接读，
    不装 python-docx 之类的第三方库。
  - 只读输入路径、只写 --out 路径；不联网、不执行 shell、不 eval、不动态导入。
  - 不假装能解析 PDF / .doc / .wps / 图片：直接拒绝并给出转码指引。

支持：
  .docx                     读 word/document.xml（段落 / 表格 / 标题）
  .odt                      读 content.xml（text:p / text:h）
  .txt .md .log 等纯文本    自动探测编码（utf-8-sig / utf-8 / gb18030 / utf-16 / big5）
  无扩展名                  按纯文本试读

不支持（明确拒绝，给出指引）：
  .pdf .doc .wps .rtf .pages  以及任何二进制文件

用法：
  python prepare_input.py <输入文件> [--out 输出.md]
                          [--encoding 自动|utf-8|gb18030|...]
                          [--strip-watermark] [--headings]
                          [--keep-blank] [--stdout] [--quiet]

退出码：
  0 成功   2 不支持的格式 / 读取失败   3 输出内容疑似不可用（<100 字）
"""

import argparse
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

# 文本类扩展名（按纯文本读）
TEXT_EXT = {".txt", ".md", ".markdown", ".text", ".log", ".csv", ".rst", ""}
# 明确拒绝
REFUSE_EXT = {
    ".pdf": "PDF 需要先转成文本：用阅读器/WPS 另存为 txt，或直接把正文复制进 txt 文件。",
    ".doc": "老版 .doc 是二进制格式：用 Word/WPS 另存为 .docx 或 .txt 再来。",
    ".wps": ".wps 是二进制格式：用 WPS 另存为 .docx 或 .txt 再来。",
    ".rtf": "RTF 中文编码复杂：用 Word/WPS 另存为 .txt 再来。",
    ".pages": ".pages 需先在 Pages 里导出为 .docx 或 .txt。",
    ".xls": "表格文件：把剧本正文列复制进 txt，或另存为 csv 后指定 --encoding。",
    ".xlsx": "表格文件：把剧本正文列复制进 txt，或另存为 csv 后指定 --encoding。",
    ".pptx": "演示文件：把讲稿文本复制进 txt。",
}

# 噪声行规则（仅在 --strip-watermark 时启用）
# 分两级，避免误伤台词：
#   STRONG：整行匹配即删（纯页码、纯分隔线），不影响任何正常台词
#   WEAK  ：命中关键词才删，且必须同时满足「无句末标点」+「长度 ≤30」——
#           否则像「十五。扫码还是现金？」这种含"扫码"的台词会被误杀
STRONG_PATTERNS = [
    r"^\s*\d{1,4}\s*$",                 # 纯页码
    r"^\s*[-—–·•\.]{2,}\s*$",           # 纯分隔线
    r"^\s*第?\s*\d{1,4}\s*页?\s*$",     # 「- 3 -」「第3页」一类孤立页码
]
WEAK_PATTERNS = [
    r"(水印|盗版必究|侵权|举报|本站|笔趣|顶点小说|八一中文|全文免费阅读)",
    r"(扫码|长按识别|长按关注|关注公众号|加微信|加QQ|QQ群|微信群|客服微信)",
    r"(本章未完|未完待续|下章更精彩|更多精彩|精彩继续|请记住本站|记住我们的网址)",
    r"(手机阅读|手机端|APP下载|下载APP|客户端下载|阅读软件)",
    r"^https?://\S*$",
]
STRONG_RE = [re.compile(p) for p in STRONG_PATTERNS]
WEAK_RE = [re.compile(p) for p in WEAK_PATTERNS]
# 有句末标点的行一律视为「有内容的行」，不删
SENTENCE_END_RE = re.compile(r"[。！？!?…）)\"」』]")
WEAK_MAX_LEN = 30

MAX_UNCOMPRESSED = 80 * 1024 * 1024  # zip 解压总量上限，防异常包


# ---------------------------------------------------------------- 读取：纯文本

def detect_encoding(raw, forced=None):
    """返回 (encoding, text)。forced 非空时直接按指定编码解码。"""
    if forced:
        return forced, raw.decode(forced, errors="replace")

    # 1) BOM
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig", raw.decode("utf-8-sig", errors="replace")
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return "utf-16", raw.decode("utf-16", errors="replace")

    # 2) 严格 UTF-8（strict，避免把 GBK 误判成 UTF-8）
    try:
        return "utf-8", raw.decode("utf-8")
    except UnicodeDecodeError:
        pass

    # 3) 中文常见向后兼容编码
    for enc in ("gb18030", "big5", "utf-16", "latin-1"):
        try:
            return enc, raw.decode(enc)
        except UnicodeDecodeError:
            continue

    return "utf-8(replace)", raw.decode("utf-8", errors="replace")


def read_plain(path, forced=None):
    with open(path, "rb") as f:
        raw = f.read()
    enc, text = detect_encoding(raw, forced)
    return text, enc


# ---------------------------------------------------------------- 读取：docx

def _safe_zip_names(z):
    total = sum(i.file_size for i in z.infolist())
    if total > MAX_UNCOMPRESSED:
        raise ValueError(f"压缩包解压后体积过大（{total/1024/1024:.1f}MB），已中止")
    for n in z.namelist():
        if n.startswith("/") or n.startswith("\\") or ".." in n.split("/"):
            raise ValueError(f"压缩包内含非法路径项：{n}")


def _docx_para_text(p):
    parts = []
    for node in p.iter():
        tag = node.tag
        if tag == W + "t":
            parts.append(node.text or "")
        elif tag == W + "tab":
            parts.append("\t")
        elif tag in (W + "br", W + "cr"):
            parts.append("\n")
    return "".join(parts)


def _docx_style(p):
    pPr = p.find(W + "pPr")
    if pPr is None:
        return ""
    ps = pPr.find(W + "pStyle")
    if ps is None:
        return ""
    return (ps.get(W + "val") or "").strip()


def _is_heading(style):
    s = style.lower()
    if not s:
        return 0
    if s.startswith("heading") or s.startswith("标题"):
        m = re.search(r"(\d)", style)
        return int(m.group(1)) if m else 1
    if re.match(r"^\d$", s):  # 有些模板直接写 "1"/"2"
        return int(s)
    return 0


def read_docx(path, use_headings=True):
    with zipfile.ZipFile(path) as z:
        _safe_zip_names(z)
        if "word/document.xml" not in z.namelist():
            raise ValueError("不是有效的 .docx（缺少 word/document.xml）")
        xml = z.read("word/document.xml")

    root = ET.fromstring(xml)
    body = root.find(W + "body")
    if body is None:
        raise ValueError("docx 结构异常（缺少 body）")

    lines = []
    for node in body:
        tag = node.tag
        if tag == W + "p":
            text = _docx_para_text(node)
            if use_headings:
                lv = _is_heading(_docx_style(node))
                if lv and text.strip():
                    text = "#" * min(lv, 6) + " " + text.strip()
            lines.append(text.rstrip())
        elif tag == W + "tbl":
            for tr in node.findall(W + "tr"):
                cells = []
                for tc in tr.findall(W + "tc"):
                    ct = " ".join(
                        _docx_para_text(p).strip()
                        for p in tc.findall(W + "p")
                    )
                    cells.append(ct.strip())
                lines.append(" | ".join(c for c in cells if c))
            lines.append("")
        # 其它节点（sectPr 等）忽略

    return "\n".join(lines), "docx(zip+xml)"


# ---------------------------------------------------------------- 读取：odt

def read_odt(path):
    with zipfile.ZipFile(path) as z:
        _safe_zip_names(z)
        if "content.xml" not in z.namelist():
            raise ValueError("不是有效的 .odt（缺少 content.xml）")
        xml = z.read("content.xml")

    root = ET.fromstring(xml)
    lines = []
    for node in root.iter():
        tag = node.tag.split("}")[-1]
        if tag in ("p", "h"):
            text = "".join(node.itertext()).strip()
            if text:
                if tag == "h":
                    text = "## " + text
                lines.append(text)
    return "\n".join(lines), "odt(zip+xml)"


# ---------------------------------------------------------------- 清洗与统计

def is_noise(line):
    """判断一行是否为噪声（页眉页脚 / 水印 / 广告）。分级判定，宁可漏删不可误删。"""
    if any(r.match(line) for r in STRONG_RE):
        return True
    s = line.strip()
    if len(s) > WEAK_MAX_LEN:
        return False
    if SENTENCE_END_RE.search(s):      # 有句末标点 → 当成台词 / 正文，不删
        return False
    return any(r.search(s) for r in WEAK_RE)


def clean_text(text, strip_watermark=False, max_blank=1):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00a0", " ").replace("\ufeff", "")

    out = []
    blank = 0
    removed = []
    for line in text.split("\n"):
        s = line.rstrip()
        if not s.strip():
            blank += 1
            if max_blank is not None and blank > max_blank:
                continue
            out.append("")
            continue
        blank = 0
        if strip_watermark and is_noise(s):
            removed.append(s.strip())
            continue
        out.append(s)

    res = "\n".join(out).strip("\n") + "\n"
    return res, removed


def scene_hint(text):
    """轻量场次预估，仅供参考；正式统计以 extract_stats.py 为准。"""
    pats = [
        r"^\s*场\s*\d", r"^\s*第\s*[0-9一二三四五六七八九十百]+\s*[场幕集]",
        r"^\s*[0-9]+\s*[.、]\s*(内|外|INT|EXT)", r"^\s*[【\[]\s*第",
        r"^\s*场景\s*[0-9一二三四五六七八九十]+", r"^\s*Scene\s*\d",
        r"^\s*镜头\s*\d", r"^\s*(INT|EXT)\.?\s",
    ]
    n = 0
    for line in text.split("\n"):
        s = line.strip()
        if not s:
            continue
        if any(re.match(p, s, re.I) for p in pats):
            n += 1
    return n


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    ap = argparse.ArgumentParser(
        description="前置转码：把 docx/odt/任意编码文本统一转成 UTF-8 纯文本")
    ap.add_argument("file", help="输入文件")
    ap.add_argument("--out", help="输出路径（默认：<输入名>.prepared.md）")
    ap.add_argument("--encoding", default=None,
                    help="强制输入编码（仅纯文本有效，默认自动探测 utf-8/gb18030/utf-16…）")
    ap.add_argument("--strip-watermark", action="store_true",
                    help="去除页码、水印、广告、网址一类噪声行")
    ap.add_argument("--headings", action="store_true",
                    help="docx：把标题样式段落转成 Markdown # 标记（默认开启，用 --no-headings 关闭）")
    ap.add_argument("--no-headings", dest="headings", action="store_false")
    ap.add_argument("--keep-blank", action="store_true",
                    help="保留连续空行（默认最多保留 1 行空行）")
    ap.add_argument("--stdout", action="store_true", help="只打印到屏幕，不写文件")
    ap.add_argument("--quiet", action="store_true", help="只输出结果路径")
    ap.set_defaults(headings=True)
    args = ap.parse_args()

    src = args.file
    if not os.path.isfile(src):
        print(f"[错误] 文件不存在：{src}", file=sys.stderr)
        sys.exit(2)

    ext = os.path.splitext(src)[1].lower()
    stem = os.path.splitext(os.path.basename(src))[0]

    if ext in REFUSE_EXT:
        print(f"[不支持] {ext} —— {REFUSE_EXT[ext]}")
        print("提示：本 Skill 是纯文本处理器，不内置 PDF/二进制解析。"
              "转好文本后再跑 prepare_input.py。")
        sys.exit(2)

    try:
        if ext == ".docx":
            text, src_kind = read_docx(src, use_headings=args.headings)
            enc = "utf-8（内部 XML）"
        elif ext == ".odt":
            text, enc = read_odt(src)
            src_kind = "odt"
            enc = "utf-8（内部 XML）"
        else:
            text, enc = read_plain(src, args.encoding)
            src_kind = "text"
    except zipfile.BadZipFile:
        print(f"[错误] {ext} 不是有效压缩包（可能改了后缀名），请确认文件真实格式。",
              file=sys.stderr)
        sys.exit(2)
    except Exception as e:
        print(f"[错误] 读取失败：{e}", file=sys.stderr)
        sys.exit(2)

    text, removed = clean_text(text,
                               strip_watermark=args.strip_watermark,
                               max_blank=None if args.keep_blank else 1)

    chars = len(re.sub(r"\s", "", text))
    lines_n = len([l for l in text.split("\n") if l.strip()])
    scenes = scene_hint(text)

    if args.stdout:
        print(text)
        sys.exit(0)

    out = args.out or (os.path.join(os.path.dirname(os.path.abspath(src)),
                                    stem + ".prepared.md"))
    try:
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
    except Exception as e:
        print(f"[错误] 写入失败：{e}", file=sys.stderr)
        sys.exit(2)

    if args.quiet:
        print(out)
        sys.exit(0)

    print("前置转码完成")
    print(f"  输入      ：{os.path.basename(src)}（{src_kind}，编码 {enc}）")
    print(f"  输出      ：{out}")
    print(f"  净字符数  ：{chars}")
    print(f"  有效行数  ：{lines_n}")
    print(f"  疑似场次  ：{scenes}（以 extract_stats.py 统计为准）")
    if removed:
        print(f"  剔除噪声  ：{len(removed)} 行 → " + " | ".join(removed[:8])
              + ("…" if len(removed) > 8 else ""))
        print("              （宁可漏删不误删：含句末标点的行一律保留；"
              "删错了就去掉 --strip-watermark 重跑）")

    if chars < 100:
        print("\n[警告] 抽取内容不足 100 字，可能是扫描件/图片型文档或空文档。")
        print("       PDF 扫描件需先做 OCR 或人工转写，本 Skill 不做图像识别。")
        sys.exit(3)
    if chars < 500:
        print(f"\n[警告] 净字符数 {chars} < 500，低于样本量门槛，"
              "统计与文风指纹不可靠，建议补充素材。")
    if scenes < 3:
        print(f"\n[提示] 疑似场次 {scenes} < 3。若确认有场次标记但没被识别，"
              "请核对写法是否在支持列表内，或人工补场号。")
    sys.exit(0)


if __name__ == "__main__":
    main()
