#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""align_xtable_full.py — x-table 表格对齐（统一算法 v4，2026-12-20 用户定稿：行级超宽退出＋两路整体对齐）。

宽度口径：显示宽度——中文/全角（codepoint>0x7F）2 格、×（U+00D7）1 格、ASCII 1 格、
Tab 计 4 格。

算法（v4）：
- 第一步 整体模拟对齐：全部数据行一起取列宽（每列=该列最大显示宽），空格补齐、
  列间单 Tab、末列不补尾，逐行模拟渲染；逐行计算模拟行整行显示宽度（补入空格
  每格计 1、每个分隔 Tab 计 4）。
- 判定：模拟行显示宽度 >100（严格大于，恰 100 不触发）的数据行=超宽行。若无
  超宽行，第一步结果即最终对齐。
- 两路整体对齐：未超宽行剔除后重新取列宽（仅由未超宽行决定）整体对齐；全部
  超宽行作为一组整体对齐（列宽仅由超宽行集决定，同样空格补齐、列间单 Tab、
  末列不补尾）。
- 表头对齐未超宽行几何列起点（表头超宽按自身宽补齐防粘连）；表头不参与超宽
  判定。**若全部行超宽（不存在不超宽行），第一步结果即最终对齐——表头随第一
  步几何一并参与对齐。**
- 空行原样保留（用户主动分行）；同文件多张 <x-table> 逐块独立。
- 补齐用空格（勿靠补 Tab，空 token 跳制表位会错位）；列间一个 Tab；末列不补尾。
- 写回前断言：单元格 token 前后完全一致；未超宽各行与超宽各行（两路各自几何
  内）列起点分别一致。

用法：python align_xtable_full.py [--write] [--only <子串>] <路径 ...>
默认 dry-run（只打印差异）；--write 才写回。
保留原换行（CRLF/LF）、末尾换行、非 x-table 文本、空行原样。
"""
import argparse
import difflib
import os

THRESHOLD = 100  # 超宽行阈值（模拟行显示宽度，严格大于）
TAB_WIDTH = 4    # 分隔 Tab 的显示格数


def disp_width(s):
    """显示格数：×按1格、中文/全角（codepoint>0x7F）按2格、其余ASCII按1格。"""
    return sum(1 if ch == "×" else (2 if ord(ch) > 0x7F else 1) for ch in s)


def split_cells(line):
    return [p.strip() for p in line.split("\t") if p.strip()]


def col_widths(rows, ncol):
    return [max(disp_width(r[c]) for r in rows) for c in range(ncol)]


def render_row(cells, colw):
    out = [cells[c] + " " * (colw[c] - disp_width(cells[c])) for c in range(len(cells) - 1)]
    out.append(cells[-1])
    return "\t".join(out)


def row_line_width(cells, colw):
    """按 colw 几何模拟渲染后的整行显示宽度：前 n-1 列恰补到列宽、末列不补尾、
    列间单 Tab（每 Tab 计 4）。"""
    return sum(colw[:-1]) + disp_width(cells[-1]) + TAB_WIDTH * (len(cells) - 1)


def col_starts(line):
    """按宽度规则计算行内各列（含末列）起点格数（Tab 计 4），用于对齐校验。"""
    offs, pos = [], 0
    for cell in line.split("\t"):
        offs.append(pos)
        pos += disp_width(cell) + TAB_WIDTH
    return offs


def expected_lines(header, rows_seq):
    """统一算法 v4 期望行：[表头行] + 按文件序的各数据行。返回 (lines, overs)。"""
    ncol = len(header)
    colw_all = col_widths(rows_seq, ncol)
    overs = [row_line_width(r, colw_all) > THRESHOLD for r in rows_seq]
    keep = [r for r, o in zip(rows_seq, overs) if not o]
    exit_rows = [r for r, o in zip(rows_seq, overs) if o]
    colw_x = col_widths(exit_rows, ncol) if exit_rows else None  # 超宽行整体几何
    if keep:
        colw = col_widths(keep, ncol)
        hw = [max(colw[c], disp_width(header[c])) for c in range(ncol)]
    else:  # 全部超宽：第一步结果即最终对齐，表头随第一步几何一并参与对齐
        colw = None
        hw = [max(colw_all[c], disp_width(header[c])) for c in range(ncol)]
    lines = [render_row(header, hw)]
    for r, o in zip(rows_seq, overs):
        lines.append(render_row(r, colw_x if o else colw))
    return lines, overs


def process_block(block, path):
    """block: <x-table> 到 </x-table> 的行（含两端）。返回对齐后的块；无变化返回 None。"""
    body = block[1:-1]
    header = None
    rows_seq = []
    slot = []  # 与 body 等长：None=表头/数据行位，str=空行原文
    for l in body:
        cells = split_cells(l)
        if not cells:
            slot.append(l)
            continue
        slot.append(None)
        if header is None:
            header = cells
        else:
            rows_seq.append(cells)
    if header is None or not rows_seq:
        return None
    ncol = len(header)
    for r in rows_seq:
        if len(r) != ncol:
            raise SystemExit(f"{path}: 列数不一致（应为 {ncol}）：{r}")
    expected, overs = expected_lines(header, rows_seq)
    # 重组块：空行原样保留在原位置，表头/数据行按期望顺序填入
    out, k = [], 0
    for s in slot:
        if s is None:
            out.append(expected[k])
            k += 1
        else:
            out.append(s)
    # 校验：token 一致
    def toks(lines):
        return [split_cells(l) for l in lines if split_cells(l)]
    if toks(body) != toks(out):
        raise SystemExit(f"{path}: 对齐后单元格内容发生变化，中止")
    # 校验：未超宽各行与超宽各行（两路各自几何内）列起点分别一致
    li = 1  # expected[0] 为表头
    ref_starts = {False: None, True: None}  # o -> 该路首见列起点
    for o in overs:
        st = tuple(col_starts(expected[li]))
        ref = ref_starts[o]
        if ref is None:
            ref_starts[o] = st
        elif st != ref:
            raise SystemExit(f"{path}: {'超宽' if o else '未超宽'}行列起点不一致")
        li += 1
    if out == body:
        return None
    return [block[0]] + out + [block[-1]]


def find_xblocks(lines):
    blocks = []
    start = None
    for i, ln in enumerate(lines):
        if ln.strip().startswith("<x-table"):
            start = i
        elif ln.strip() == "</x-table>" and start is not None:
            blocks.append((start, i))
            start = None
    return blocks


def process_file(path):
    with open(path, "r", encoding="utf-8", newline="") as fo:
        text = fo.read()
    nl = "\r\n" if "\r\n" in text else "\n"
    trailing_nl = text.endswith(nl)
    lines = text.split(nl)
    if lines and lines[-1] == "":
        lines = lines[:-1]

    blocks = find_xblocks(lines)
    new_lines = list(lines)
    changed = False
    for start, end in reversed(blocks):
        new_block = process_block(new_lines[start:end + 1], path)
        if new_block is not None:
            changed = True
            new_lines = new_lines[:start] + new_block + new_lines[end + 1:]
    if not changed:
        return None
    out = nl.join(new_lines)
    if trailing_nl:
        out += nl
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--only", default=None)
    args = ap.parse_args()

    for p in args.paths:
        if os.path.isdir(p):
            files = [os.path.join(r, fn) for r, _, fs in os.walk(p) for fn in fs if fn.endswith(".xml")]
        else:
            files = [p]
        for fp in files:
            if args.only and args.only not in fp:
                continue
            result = process_file(fp)
            if result is None:
                continue
            if args.write:
                with open(fp, "w", encoding="utf-8", newline="") as fo:
                    fo.write(result)
                print("WROTE:", fp)
            else:
                print("=== DIFF:", fp, "===")
                orig = open(fp, encoding="utf-8").read()
                for line in difflib.unified_diff(orig.splitlines(), result.splitlines(), "orig", "new", lineterm=""):
                    print(line)


if __name__ == "__main__":
    main()
