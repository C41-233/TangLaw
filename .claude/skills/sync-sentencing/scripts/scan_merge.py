#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scan_merge.py — 同客体合并校验（只读，不修改任何文件）。

src/附录/4-量刑表 内 殴打/过失杀伤 行：同一刑罚级文件里 客体+十恶+法条
相同仍拆多行的组即未并（skill「同一主体多行合并」客体键；标记（斗殴/故殴/
无）、后果情形、X 主体差异均不阻止合并；其他罪行不归此合并惯例，不扫）。
无输出即"未发现同客体同键未并组"＝合规。

（历史注：原第一段「按 config/情节合并配置.txt 的 [合并] 规则扫尚可合并的
行」已随该配置于 2026-12-12 经用户裁定废除删除——情节并/分一律以基准表行集
为准（SKILL.md 铁律 10「投影镜像基准行」），同值不构成并的理由，不再存在
独立的「可合并」扫描口径。）

用法：
  python scan_merge.py [--root <仓库根>]
  默认仓库根由脚本位置推导（.claude 与 .zcode 两种路径均可）。
"""
import argparse
from pathlib import Path

# 格内换行的字面形式（两个字符：反斜杠 + n，非真实换行）
NL = "\\" + "n"

ZUI_NORM = {
    "斗殴": "殴打", "故殴": "殴打", "殴打": "殴打",
    "过失伤": "过失杀伤", "过失杀": "过失杀伤", "过失杀伤": "过失杀伤",
}

# 同客体合并校验覆盖的罪行（合并惯例所辖罪名块；其余罪行不扫）
KEBI_ZUI = ("殴打", "过失杀伤")


def cells(line):
    return [c.strip() for c in line.split("\t") if c.strip()]


def extract_kehu(seg):
    """情形段 -> 客体：剥首部（标记）/（X犯）括号，再以首个「（」截断取客体
    （兼容嵌套括号形如 同居继父（（用器物）致血…）——单层 rfind 剥壳会错位）。"""
    s = seg.strip()
    while s.startswith("（"):
        j = s.find("）")
        if j < 0:
            break
        inner = s[1:j]
        if inner.endswith("犯") or inner in ("斗殴", "故殴", "殴打"):
            s = s[j + 1:]
        else:
            break
    j = s.find("（")
    return s[:j] if j >= 0 else s


def scan_kebi_file(path, rel, out):
    """同客体合并校验：4-量刑表（殴打/过失杀伤）内，同文件里 客体+十恶+法条
    相同仍拆多行的组即未并，逐组产出一条可读清单。"""
    lines = [l.rstrip("\r\n") for l in path.read_text(encoding="utf-8-sig").splitlines()]
    groups = {}
    for idx, l in enumerate(lines):
        cs = cells(l)
        if len(cs) != 4:
            continue
        zui = ZUI_NORM.get(cs[0])
        if zui not in KEBI_ZUI:
            continue
        for seg in cs[1].split(NL):
            seg = seg.strip()
            if not seg:
                continue
            groups.setdefault((zui, extract_kehu(seg), cs[2], cs[3]), []).append((idx, seg))
    for (zui, kehu, shie, ft), rows in groups.items():
        byrow = {}
        for idx, seg in rows:
            byrow.setdefault(idx, []).append(seg)
        if len(byrow) < 2:
            continue
        detail = "｜".join(f"L{idx + 1}「{NL.join(byrow[idx])}」" for idx in sorted(byrow))
        out.append(f"4-量刑表[{path.stem}] {zui} 客体={kehu} {shie}@{ft}：{len(byrow)} 行未并 — {detail}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    args = ap.parse_args()

    if args.root:
        root = Path(args.root)
    else:
        # .claude/skills/sync-sentencing/scripts -> repo；.zcode 链接路径同样成立
        root = Path(__file__).resolve().parents[4]

    # 同客体合并校验（4-量刑表 殴打/过失杀伤）
    kebi = []
    l4 = root / "src" / "附录" / "4-量刑表"
    for path in sorted(l4.rglob("*.xml")):
        scan_kebi_file(path, str(path.relative_to(root)), kebi)

    if kebi:
        print(f"发现 {len(kebi)} 组同客体同键未并组（十恶、法条相等应并）：")
        for f in kebi:
            print(" ", f)
    else:
        print("未发现同客体同键未并组")


if __name__ == "__main__":
    main()
