#!/usr/bin/env python3
"""check_xtable.py — x-table / 4-量刑表 结构畸形只读检查。

规则见同目录 SKILL.md：
1. 每个 <x-table> 块：数据行有效格数 == 表头有效格数（按块独立）；
2. 表头缺失（块内数据行先于表头）；
3. 数据行首格（行名）为空；
4. <x-table 未闭合；
5. src/附录/4-量刑表/ 下 x-table 块外的含 Tab 数据行必须恰好 4 个有效格。

用法：python check_xtable.py [路径...] [--only <文件名子串>]
退出码：0=无畸形；1=有畸形；2=参数/路径错误。
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
DEFAULT_ROOT = REPO / "src"
LIANGXING_DIR = "附录" + chr(92) + "4-量刑表" + chr(92)  # Windows 分隔符；另有正斜杠形态
LIANGXING_ALT = "附录/4-量刑表/"


def is_liangxing(path: Path) -> bool:
    s = str(path)
    return LIANGXING_ALT in s.replace(chr(92), "/") and "4-量刑表" in s


def effective_tokens(line: str):
    return [t for t in line.rstrip("\r\n").split("\t") if t.strip()]


def disp_width(s: str) -> int:
    """显示宽度：×（U+00D7）按 1 格，中文/全角（codepoint>0x7F）按 2 格，其余 ASCII 1 格。
    与同 skill 的 align_xtable_full.py 一致。"""
    return sum(1 if ch == "×" else (2 if ord(ch) > 0x7F else 1) for ch in s)


def cell_chars(s):
    """字符数（超长判定用）：含字面 \\n 的格取最长单行；每字符计 1。
    与同 skill 的 align_xtable_full.py 保持一致。"""
    return max(len(part) for part in s.split("\\n"))


def is_oversized(rows):
    return any(cell_chars(c) > 10 for r in rows for c in r)


def build_groups(rows_seq, blank_before):
    """相邻（中间无空行）且第一列相等 → 同组。"""
    groups = []
    for i, r in enumerate(rows_seq):
        if i > 0 and not blank_before[i] and rows_seq[i - 1][0] == r[0]:
            groups[-1].append(i)
        else:
            groups.append([i])
    return groups


def expected_aligned_lines(header, rows_seq, blank_before):
    """按统一对齐算法（2026-12-20 用户定稿，与 align_xtable_full.py 一致）生成期望行：
    分组（相邻连续同首列）→ 组内任一数据格字符数>10 的组为超长组、退出整表对齐；
    每个超长组各自按组内行集取列宽，所有非超长组按整体行集取列宽；
    空格补齐、列间单 Tab、末列不补尾；表头对齐整体列起点（超宽按自身宽防粘连）。"""
    ncol = len(header)
    groups = build_groups(rows_seq, blank_before)
    overs = [is_oversized([rows_seq[i] for i in g]) for g in groups]
    whole_idx = [i for g, o in zip(groups, overs) if not o for i in g]
    if whole_idx:
        colw = [max(disp_width(rows_seq[i][c]) for i in whole_idx) for c in range(ncol)]
        hw = [max(colw[c], disp_width(header[c])) for c in range(ncol)]
    else:  # 整体路为空：表头按自身宽
        colw = None
        hw = [disp_width(header[c]) for c in range(ncol)]
    lines = ["\t".join(
        (header[c] + " " * (hw[c] - disp_width(header[c]))) if c < ncol - 1 else header[-1]
        for c in range(ncol))]
    for g, o in zip(groups, overs):
        use = colw if not o else [max(disp_width(rows_seq[i][c]) for i in g) for c in range(ncol)]
        for i in g:
            r = rows_seq[i]
            lines.append("\t".join(
                (r[c] + " " * (use[c] - disp_width(r[c]))) if c < ncol - 1 else r[-1]
                for c in range(ncol)))
    return lines


def check_file(path: Path):
    """返回 (该文件的畸形清单, 对齐问题清单, 块数)。"""
    issues = []
    align_issues = []
    text = path.read_text(encoding="utf-8-sig")
    lines = text.split("\n")
    in_block = False
    header_count = None
    header_tokens = None
    header_line = None
    block_count = 0
    block_items = []  # ("row",(行号,strip后行)) / ("blank",None)；空行作分组边界参与对齐校验
    block_uniform = True  # 列数是否一致（不一致时跳过对齐校验）
    lx = is_liangxing(path)

    for idx, raw in enumerate(lines, 1):
        stripped = raw.strip()
        if "<x-table" in raw:
            if in_block:
                issues.append(f"{path}:{idx}  嵌套的 <x-table（上一块未闭合，表头@{header_line}）")
            in_block = True
            header_count = None
            header_tokens = None
            header_line = None
            block_items = []
            block_uniform = True
            block_count += 1
            continue
        if "</x-table" in raw:
            if not in_block:
                issues.append(f"{path}:{idx}  多余的 </x-table（无对应开启）")
                in_block = False
                header_count = None
                header_tokens = None
                continue
            # 对齐校验（仅列数一致的块；报告级，不影响退出码）
            # row_items_all[0] 为表头行，数据行自其之后开始
            row_items_all = [v for k, v in block_items if k == "row"]
            if block_uniform and header_tokens and len(row_items_all) >= 2:
                rows_seq = [effective_tokens(bl) for _, bl in row_items_all[1:]]
                blank_flags, seen_blank = [], True
                for k, _v in block_items:
                    if k == "blank":
                        seen_blank = True
                    else:
                        blank_flags.append(seen_blank)
                        seen_blank = False
                blank_before = blank_flags[1:]  # 去掉表头位
                if all(len(r) == len(header_tokens) for r in rows_seq):
                    expected = expected_aligned_lines(header_tokens, rows_seq, blank_before)
                    actual = [bl for _, bl in row_items_all]
                    bad = [n for n, (ex, ac) in enumerate(zip(expected, actual), 1) if ex != ac]
                    if bad:
                        align_issues.append(
                            f"{path}:{header_line}  未对齐 {len(bad)}/{len(actual)} 行（@{row_items_all[bad[0]-1][0]}）"
                        )
            in_block = False
            header_count = None
            header_tokens = None
            continue

        if not stripped:
            if in_block:
                block_items.append(("blank", None))
            continue

        if in_block:
            block_items.append(("row", (idx, stripped)))
            toks = effective_tokens(raw)
            if header_count is None:
                header_count = len(toks)
                header_tokens = toks
                header_line = idx
                if not toks:
                    issues.append(f"{path}:{idx}  表头行无有效格")
                continue
            if not toks:
                issues.append(f"{path}:{idx}  数据行无有效格（表头@{header_line} {header_count} 格）")
                continue
            # 行格数多于表头 = generator 会静默丢格（physicalCols 由表头决定），必须报畸形
            if len(toks) != header_count:
                block_uniform = False
                issues.append(
                    f"{path}:{idx}  列数不符 表头{header_count}/行{len(toks)}（表头@{header_line}）  {stripped[:40]}"
                )
        elif lx and "\t" in raw and not stripped.startswith("<"):
            toks = effective_tokens(raw)
            if len(toks) != 4:
                issues.append(
                    f"{path}:{idx}  4-量刑表块外行应为4格/实{len(toks)}  {stripped[:40]}"
                )

    if in_block:
        issues.append(f"{path}  文件结束仍有未闭合的 <x-table（表头@{header_line}）")
    return issues, align_issues, block_count


def main():
    args = sys.argv[1:]
    only = None
    paths = []
    i = 0
    while i < len(args):
        if args[i] == "--only":
            i += 1
            if i >= len(args):
                print("--only 缺少参数", file=sys.stderr)
                sys.exit(2)
            only = args[i]
        else:
            paths.append(args[i])
        i += 1

    roots = [Path(p) for p in paths] if paths else [DEFAULT_ROOT]
    files = []
    for r in roots:
        if not r.exists():
            print(f"路径不存在：{r}", file=sys.stderr)
            sys.exit(2)
        if r.is_file():
            files.append(r)
        else:
            files.extend(sorted(p for p in r.rglob("*.xml") if p.is_file()))
    if only:
        files = [f for f in files if only in f.name]
    if not files:
        print("未找到待检文件", file=sys.stderr)
        sys.exit(2)

    all_issues = []
    all_align = []
    total_blocks = 0
    for f in files:
        try:
            issues, align, blocks = check_file(f)
        except UnicodeDecodeError as e:
            all_issues.append(f"{f}  非UTF-8可解码：{e}")
            continue
        total_blocks += blocks
        all_issues.extend(issues)
        all_align.extend(align)

    if all_issues:
        print("\n".join(all_issues))
        print(f"\n畸形 {len(all_issues)} 处（{len(files)} 文件 / {total_blocks} 表）")
        if all_align:
            print(f"（另有未对齐 {len(all_align)} 表，明细在畸形清零后重跑可见；"
                  "修复用 xtable-tool 的 align_xtable_full.py --write）")
        sys.exit(1)
    if all_align:
        print("\n".join(all_align))
        print(f"\n对齐 {len(files)} 文件 {total_blocks} 表：未对齐 {len(all_align)} 表"
              "（报告级，不影响退出码；修复用 xtable-tool 的 align_xtable_full.py --write）")
        sys.exit(0)
    print(f"OK {len(files)} 文件 {total_blocks} 表，未发现畸形，全部对齐")
    sys.exit(0)


if __name__ == "__main__":
    main()
