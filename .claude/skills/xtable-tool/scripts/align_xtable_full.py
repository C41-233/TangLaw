#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""align_xtable_full.py — x-table 表格对齐（统一算法，2026-12-20 用户定稿）。

规则：
- 分组：数据行按第一列值分组，仅相邻连续行成组（首列相同但被其他首列或
  空行隔开的不算同组）；同一组必须完全对齐。
- 超长组：组内任一数据格字符数 >10（每字符计 1，不分全角半角；含字面 \n
  的格取最长单行的字符数）→ 该组退出整表对齐。表头不参与判定。
- 对齐分两路：每个超长组各自按组内行集取列宽、独立成套；所有非超长组合
  为一个整体，按整体行集取列宽、整表一致对齐；表头起点对齐整体列起点
  （表头超宽按自身宽补齐防粘连）；整体路为空时表头按自身宽。
- 空行原样保留（用户主动分行）；同文件多张 <x-table> 逐块独立。
- 补齐用空格（勿靠补 Tab，空 token 跳制表位会错位）；列间一个 Tab；末列
  不补尾。
- 计宽两套勿混：空格补齐用显示格数（中文/全角 2、× U+00D7 1、ASCII 1）；
  超长判定用字符数（每字符 1）。
- 写回前断言：单元格 token 前后完全一致；各对齐单元内各行列起点一致。

用法：python align_xtable_full.py [--write] [--only <子串>] <路径 ...>
默认 dry-run（只打印差异）；--write 才写回。
保留原换行（CRLF/LF）、末尾换行、非 x-table 文本、空行原样。
"""
import argparse
import difflib
import os

THRESHOLD = 10  # 超长组阈值（字符数，严格大于）


def disp_width(s):
    """显示格数：×按1格、中文/全角（codepoint>0x7F）按2格、其余ASCII按1格。"""
    return sum(1 if ch == "×" else (2 if ord(ch) > 0x7F else 1) for ch in s)


def cell_chars(s):
    """字符数（超长判定用）：含字面 \\n 的格取最长单行；每字符计 1。"""
    return max(len(part) for part in s.split("\\n"))


def is_oversized(rows):
    return any(cell_chars(c) > THRESHOLD for r in rows for c in r)


def split_cells(line):
    return [p.strip() for p in line.split("\t") if p.strip()]


def col_widths(rows, ncol):
    return [max(disp_width(r[c]) for r in rows) for c in range(ncol)]


def render_row(cells, colw):
    out = [cells[c] + " " * (colw[c] - disp_width(cells[c])) for c in range(len(cells) - 1)]
    out.append(cells[-1])
    return "\t".join(out)


def col_starts(line):
    """按宽度规则计算行内各列（含末列）起点格数，用于对齐校验。"""
    offs, pos = [], 0
    for cell in line.split("\t"):
        offs.append(pos)
        pos += disp_width(cell) + 1  # +1 = 一个 Tab
    return offs


def build_groups(rows_seq, blank_before):
    """相邻（中间无空行）且第一列相等 → 同组。返回 list[list[行下标]]。"""
    groups = []
    for i, r in enumerate(rows_seq):
        if i > 0 and not blank_before[i] and rows_seq[i - 1][0] == r[0]:
            groups[-1].append(i)
        else:
            groups.append([i])
    return groups


def expected_lines(header, rows_seq, blank_before):
    """统一算法期望行：[表头行] + 按文件序的各数据行。"""
    ncol = len(header)
    groups = build_groups(rows_seq, blank_before)
    overs = [is_oversized([rows_seq[i] for i in g]) for g in groups]
    whole_idx = [i for g, o in zip(groups, overs) if not o for i in g]
    if whole_idx:
        colw = col_widths([rows_seq[i] for i in whole_idx], ncol)
        hw = [max(colw[c], disp_width(header[c])) for c in range(ncol)]
    else:  # 整体路为空：表头按自身宽
        colw = None
        hw = [disp_width(header[c]) for c in range(ncol)]
    lines = [render_row(header, hw)]
    for g, o in zip(groups, overs):
        use = colw if not o else col_widths([rows_seq[i] for i in g], ncol)
        lines.extend(render_row(rows_seq[i], use) for i in g)
    return lines, groups, overs


def process_block(block, path):
    """block: <x-table> 到 </x-table> 的行（含两端）。返回对齐后的块；无变化返回 None。"""
    body = block[1:-1]
    header = None
    rows_seq, blank_before = [], []
    slot = []  # 与 body 等长：None=表头/数据行位，str=空行原文
    prev_blank = True
    for l in body:
        cells = split_cells(l)
        if not cells:
            slot.append(l)
            prev_blank = True
            continue
        slot.append(None)
        if header is None:
            header = cells
        else:
            blank_before.append(prev_blank)
            rows_seq.append(cells)
        prev_blank = False
    if header is None or not rows_seq:
        return None
    ncol = len(header)
    for r in rows_seq:
        if len(r) != ncol:
            raise SystemExit(f"{path}: 列数不一致（应为 {ncol}）：{r}")
    expected, groups, overs = expected_lines(header, rows_seq, blank_before)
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
    # 校验：各对齐单元内各行列起点一致
    li = 1  # expected[0] 为表头
    for g, o in zip(groups, overs):
        starts = {tuple(col_starts(expected[li + j])) for j in range(len(g))}
        if len(starts) != 1:
            raise SystemExit(f"{path}: 对齐单元内列起点不一致（{'超长组' if o else '整体'}）")
        li += len(g)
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
