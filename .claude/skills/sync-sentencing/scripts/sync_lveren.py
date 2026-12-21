# -*- coding: utf-8 -*-
"""sync_lveren.py —— 略人 全链路同步（sync-sentencing 可复用脚本）

以罪刑表 `src/附录/3-罪刑表/7-贼盗律/292-拐卖人/1-略人.xml` 的**合并单表**
（title=略人，表头 客体|情节|法定刑|法条；2026-12-21 用户定为略人基准；
情节列＝目的（状态）复合词形，如 为奴婢（既遂））为基准，在两处投影
**单独新增** 略人 行（2026-12-21 用户裁：不动既有 略（卖）/略（卖）人 行——
其为略人＋略卖人历史合称词形，略卖后续另行处理，本脚本对其零触碰、
仅断言与 HEAD 逐字节一致）：

- B `src/附录/4-量刑表`：罪行列＝略人；情形列词形＝客体（目的）〔既遂省略
  标注〕／客体（目的）（未遂）／客体（致伤|致死）〔伤死档脱目的，三目的
  同值并一行〕；基准裸客体 部曲 投影词形＝凡人之部曲；十恶恒 -；组内行序＝
  （目的rank 为奴婢→为部曲→为妻妾子孙，客体rank 凡人→部曲→缌麻→小功→
  大功→期亲，状态rank 既遂→未遂→致伤→致死）——按现态 38 行实证归纳。
  插入位＝既有 略（卖）人 组之后（独立组、空行分隔；无 略（卖）人 组时插
  和诱（卖）人 组之前；再无则 SKIP 待人工定位）。
- C `src/附录/5-尊卑相犯`：罪行列＝略人；其余列逐行镜像基准（情节列含
  （既遂）逐字保留）；列数随该表表头（4 列 无十恶／5 列 带十恶＝-）。
  插入位＝既有 略（卖） 块之后（空行分隔；无 略（卖） 块时按法条序插下一
  罪组之前，如 1-凡人.xml 插 诅咒(264) 与 殴打(302) 之间；组末则追加）。
  落点：1-凡人.xml「对凡人的犯罪」＋ 3-良贱/3-部曲（部曲妻、客女）/
  2-他人部曲（部曲妻、客女） 下 5 文件（部曲→「良人对他人部曲的犯罪」表、
  其余单表「对X的犯罪」）。落盘保形幂等：新增行按该表列起点众数流式制表
  对齐（各 C 表现态为老式 Tab 骨架、非 v4 空格对齐，勿跑 align 强改）；
  值面全同→原行字节保留；同行数只换值→槽位替换。

用法（仓库根执行）：
  python .claude/skills/sync-sentencing/scripts/sync_lveren.py plan    # 只读预览
  python .claude/skills/sync-sentencing/scripts/sync_lveren.py apply   # 落盘（目标文件须无未提交改动）
  python .claude/skills/sync-sentencing/scripts/sync_lveren.py verify  # 校验（落盘==目标、略（卖）行==HEAD、非目标行==HEAD）

基准变更（改值/加行）后直接重跑 plan → apply → verify 即可。
"""
import os
import re
import subprocess
import sys
from collections import Counter, OrderedDict

sys.stdout.reconfigure(encoding="utf-8")

TAB = "\t"
CRLF = "\r\n"
TW = 4  # Tab 制表宽（列起点按 4 格进位）

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
BASE = "src/附录/3-罪刑表/7-贼盗律/292-拐卖人/1-略人.xml"
BTAB = "src/附录/4-量刑表"
CTAB = "src/附录/5-尊卑相犯"

ZUI = "略人"              # 2026-12-21 用户裁：严格写作 略人
OLD_ZUI_B = "略（卖）人"   # 既有历史合称词形（B 层，零触碰、略卖后续另行处理）
OLD_ZUI_C = "略（卖）"    # 既有历史合称词形（C 层，零触碰、略卖后续另行处理）
CRIME_TOK = (ZUI, OLD_ZUI_B, OLD_ZUI_C)

BASE_HDR = ["客体", "情节", "法定刑", "法条"]
MUDIS = ["为奴婢", "为部曲", "为妻妾子孙"]
STATES = ["既遂", "未遂", "致伤", "致死"]
VICTIMS = ["凡人", "部曲", "缌麻亲之部曲", "小功亲之部曲", "大功亲之部曲", "期亲之部曲"]
MUDI_RANK = {m: i for i, m in enumerate(MUDIS)}
OBJ_RANK = {v: i for i, v in enumerate(VICTIMS)}
STATE_RANK = {s: i for i, s in enumerate(STATES)}
B_OBJ_FORM = {"部曲": "凡人之部曲"}  # 基准裸 部曲 → B 既有投影词形；其余原样
LADDER = ["笞一十", "笞二十", "笞三十", "笞四十", "笞五十",
          "杖六十", "杖七十", "杖八十", "杖九十", "杖一百",
          "徒一年", "徒一年半", "徒二年", "徒二年半", "徒三年",
          "流二千里", "流二千五百里", "流三千里", "绞", "斩"]
PEN_OK = set(LADDER)          # 略人律文无「皆」
FATIAO_OK = {"292", "292.3"}  # 基准出现过的法条；新增须人工确认后登记

# C 落点（镜像文件）：基准客体 -> (相对 CTAB 路径, 表 title)
CFILES = OrderedDict([
    ("凡人", ("1-凡人.xml", "对凡人的犯罪")),
    ("部曲", ("3-良贱/3-部曲（部曲妻、客女）/2-他人部曲（部曲妻、客女）/-.xml", "良人对他人部曲的犯罪")),
    ("缌麻亲之部曲", ("3-良贱/3-部曲（部曲妻、客女）/2-他人部曲（部曲妻、客女）/1-缌麻亲之部曲（部曲妻、客女）.xml", "对缌麻亲之部曲的犯罪")),
    ("小功亲之部曲", ("3-良贱/3-部曲（部曲妻、客女）/2-他人部曲（部曲妻、客女）/2-小功亲之部曲（部曲妻、客女）.xml", "对小功亲之部曲的犯罪")),
    ("大功亲之部曲", ("3-良贱/3-部曲（部曲妻、客女）/2-他人部曲（部曲妻、客女）/3-大功亲之部曲（部曲妻、客女）.xml", "对大功亲之部曲的犯罪")),
    ("期亲之部曲", ("3-良贱/3-部曲（部曲妻、客女）/2-他人部曲（部曲妻、客女）/4-期亲之部曲（部曲妻、客女）.xml", "对期亲之部曲的犯罪")),
])
CFILES = OrderedDict((k, (os.path.join(CTAB, rel).replace(os.sep, "/"), title)) for k, (rel, title) in CFILES.items())


# ---------- 基础 ----------
def full(p):
    return os.path.join(ROOT, p)


def read(p):
    b = open(full(p), "rb").read()
    assert not b.startswith(bytes([239, 187, 191])), "BOM " + p
    assert b.count(b"\r\n") == b.count(b"\n") == b.count(b"\r"), "非纯 CRLF " + p
    return b.decode("utf-8").split(CRLF)


def write(p, lines):
    open(full(p), "wb").write(CRLF.join(lines).encode("utf-8"))


def head(p):
    r = subprocess.run(["git", "-C", ROOT, "show", "HEAD:" + p], capture_output=True)
    assert r.returncode == 0 and r.stdout, "git show HEAD 失败 " + p
    b = r.stdout
    assert b.count(b"\r\n") == b.count(b"\n") == b.count(b"\r"), "HEAD 非纯 CRLF " + p
    return b.decode("utf-8").split(CRLF)


def git_status(p):
    return subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--", p],
                          capture_output=True).stdout.strip()


def cells(line):
    return [c.strip() for c in line.split(TAB) if c.strip()]


def crime_of(line):
    c = cells(line)
    return c[0] if c and c[0] in CRIME_TOK else None


def dw(s):
    return sum(1 if ch == "×" else (2 if ord(ch) > 0x7F else 1) for ch in s)


def adv(pos):
    return (pos + TW) // TW * TW


def starts(line):
    out, pos = [], 0
    for tok in line.split(TAB):
        if tok.strip():
            out.append(pos)
        pos = adv(pos + dw(tok))
    return out


def flow_mkline(vals, target):
    """流式重建行（≥1 Tab 分隔）：垫 Tab 至「下一列起点−1 档」再加分隔 Tab，
    使各列起点恰落在 target（该表既有行列起点众数）上；内容超宽时自然越位。
    仅用于新增/整块重建（老式 Tab 骨架风格，勿跑 align 强改）。"""
    s, pos = "", 0
    for i, v in enumerate(vals):
        s += v
        pos += dw(v)
        if i < len(vals) - 1:
            while pos < target[i + 1] - TW:
                s += TAB
                pos = adv(pos)
            s += TAB
            pos = adv(pos)
    return s


def col_targets(rows, ncol):
    """该表既有数据行各列起点众数（取众数值中最小者），供 flow_mkline 对齐。"""
    target = []
    for c in range(ncol):
        col = Counter(starts(r)[c] for r in rows if len(starts(r)) > c)
        best = max(col.values())
        target.append(min(v for v, n in col.items() if n == best))
    return target


def substitute(line, vals):
    """把新格值替换进旧行的非空槽位，保留整行 Tab 骨架（列几何零漂移）。"""
    toks = line.split(TAB)
    slots = [i for i, t in enumerate(toks) if t.strip()]
    assert len(slots) == len(vals), "槽位数不符: %r" % (slots,)
    for i, v in zip(slots, vals):
        toks[i] = v
    return TAB.join(toks)


def show(line):
    return line.replace(TAB, "<T>")


def table_spans(L, p):
    a0 = [i for i, l in enumerate(L) if l.startswith("<x-table")]
    b0 = [i for i, l in enumerate(L) if l.startswith("</x-table")]
    assert len(a0) == len(b0) and a0, "x-table 未闭合或缺失 " + p
    return list(zip(a0, b0))


def table_title(line):
    m = re.search(r'title="([^"]*)"', line)
    return m.group(1) if m else ""


# ---------- 基准（合并单表：客体|情节=目的（状态）|法定刑|法条） ----------
def baseline():
    L = read(BASE)
    a0 = [i for i, l in enumerate(L) if l.startswith("<x-table")]
    b0 = [i for i, l in enumerate(L) if l.startswith("</x-table")]
    assert len(a0) == len(b0) == 1, "基准应为单表，现 %d 表" % len(a0)
    a, b = a0[0], b0[0]
    t = table_title(L[a])
    assert t in ("", ZUI), "基准表 title 应缺省或为「%s」: %r" % (ZUI, t)
    hdr = cells(L[a + 1])
    assert hdr == BASE_HDR, "基准表头应为 客体|情节|法定刑|法条: %r" % hdr
    rows = []
    for l in L[a + 2:b]:
        c = cells(l)
        if not c:
            continue
        assert len(c) == 4, "基准行列数异常: " + l
        mm = re.fullmatch("(%s)（(%s)）" % ("|".join(MUDIS), "|".join(STATES)), c[1])
        assert mm, "情节词形异常（应 目的（状态））: " + c[1]
        assert c[0] in OBJ_RANK, "未知客体: " + c[0]
        assert c[2] in PEN_OK, "法定刑词外: " + c[2]
        assert c[3] in FATIAO_OK, "法条词外（须人工登记 FATIAO_OK）: " + c[3]
        rows.append([c[0], mm.group(1), mm.group(2), c[2], c[3]])
    assert rows, "基准无数据行"
    assert len(set((r[0], r[1], r[2]) for r in rows)) == len(rows), "基准 (客体,目的,状态) 有重复"
    seen, cur = [], None
    for r in rows:
        if r[0] != cur:
            assert r[0] not in seen, "客体块不连续: " + r[0]
            seen.append(r[0])
            cur = r[0]
    return rows


def discover_bfiles():
    """4-量刑表 刑罚文件自动定位：文件名去数字前缀 == 刑罚名（如 4-杖七十.xml→杖七十）。"""
    out = {}
    for dirpath, _d, files in os.walk(os.path.join(ROOT, BTAB)):
        for fn in files:
            if not fn.endswith(".xml"):
                continue
            name = re.sub(r"^\d+-", "", fn[:-4])
            p = os.path.relpath(os.path.join(dirpath, fn), ROOT).replace(os.sep, "/")
            assert name not in out, "4-量刑表 刑罚文件名重复: " + name
            out[name] = p
    return out


# ---------- 目标推导 ----------
def b_expected(rows):
    """刑罚名 -> 期望 B 行（4 格）。情形词形：既遂省略标注／未遂显式／伤死脱目的；
    裸 部曲→凡人之部曲；组内序＝目的rank→客体rank→状态rank（伤死并行的多源行
    取最小源键排序，值全同并一行）。"""
    groups = OrderedDict()
    for k, mudi, state, xing, fatiao in rows:
        obj = B_OBJ_FORM.get(k, k)
        if state == "既遂":
            shie = "%s（%s）" % (obj, mudi)
        elif state == "未遂":
            shie = "%s（%s）（未遂）" % (obj, mudi)
        else:  # 致伤/致死：脱目的（三目的同值并一行）
            shie = "%s（%s）" % (obj, state)
        key = (MUDI_RANK[mudi], OBJ_RANK[k], STATE_RANK[state])
        groups.setdefault(xing, []).append((key, [ZUI, shie, "-", fatiao]))
    out = OrderedDict()
    for xing in sorted(groups, key=lambda x: LADDER.index(x)):
        items = sorted(groups[xing], key=lambda t: t[0])
        seen, vals = set(), []
        for _, v in items:
            t = tuple(v)
            if t not in seen:
                seen.add(t)
                vals.append(v)
        out[xing] = vals
    return out


def c_expected(rows, shie_col):
    """客体 -> 期望 C 行（逐行镜像基准；列数随表头）。"""
    byk = OrderedDict()
    for k, mudi, state, xing, fatiao in rows:
        byk.setdefault(k, []).append([ZUI, mudi + "（" + state + "）", xing] + shie_col + [fatiao])
    return byk


# ---------- B 计划 ----------
def b_plan(rows):
    bfiles = discover_bfiles()
    exp = b_expected(rows)
    plan, skips = OrderedDict(), []
    for name, tgt in exp.items():
        p = bfiles.get(name)
        if p is None:
            skips.append("B 无刑罚文件「%s」，%d 行 SKIP" % (name, len(tgt)))
            continue
        L = read(p)
        old_idx = [i for i, l in enumerate(L) if crime_of(l) == OLD_ZUI_B]
        idx = [i for i, l in enumerate(L) if crime_of(l) == ZUI]
        if idx:
            assert idx == list(range(idx[0], idx[0] + len(idx))), "略人行不连续 " + p
            old = [L[i] for i in idx]
            cur = [cells(o) for o in old]
            if cur == tgt:
                new = list(old)  # 值面全同：原行字节保留（幂等）
            elif len(old) == len(tgt):
                new = [substitute(o, v) for o, v in zip(old, tgt)]  # 同行数：槽位替换
            else:
                new = [old[j] if j < len(old) and cells(old[j]) == tgt[j] else TAB.join(tgt[j])
                       for j in range(len(tgt))]  # 行数变：逐位复用值同旧行
            plan.setdefault(p, []).append({"pen": name, "kind": "repair", "idx": idx, "new": new, "ins": len(tgt)})
        elif old_idx:
            assert old_idx == list(range(old_idx[0], old_idx[0] + len(old_idx))), "略（卖）人行不连续 " + p
            pos = old_idx[-1] + 1
            ins = [TAB.join(v) for v in tgt]
            block = [""] + ins if pos < len(L) and not cells(L[pos]) else [""] + ins + [""]
            plan.setdefault(p, []).append({"pen": name, "kind": "insert", "pos": pos, "block": block, "ins": len(tgt)})
        else:
            hy = [i for i, l in enumerate(L) if cells(l) and cells(l)[0] == "和诱（卖）人"]
            if hy:
                ins = [TAB.join(v) for v in tgt] + [""]
                plan.setdefault(p, []).append({"pen": name, "kind": "insert", "pos": hy[0], "block": ins, "ins": len(tgt)})
            else:
                skips.append("B %s 无 略（卖）人/和诱（卖）人 组，%d 行 SKIP（插入位置需人工定）" % (p, len(tgt)))
    return plan, skips


# ---------- C 计划 ----------
def c_plan(rows):
    plan, skips = OrderedDict(), []
    for k, (p, title) in CFILES.items():
        L = read(p)
        hit = [ab for ab in table_spans(L, p) if table_title(L[ab[0]]) == title]
        if not hit:
            skips.append("C %s 无表「%s」，SKIP" % (p, title))
            continue
        assert len(hit) == 1, "C 表「%s」未唯一定位: %s @ %s" % (title, k, p)
        a, b = hit[0]
        hdr = cells(L[a + 1])
        assert hdr in (["罪行", "*", "法定刑", "法条"], ["罪行", "*", "法定刑", "十恶", "法条"]), \
            "C 表头词形异常: %r @ %s" % (hdr, p)
        shie_col = ["-"] if "十恶" in hdr else []
        tgt = c_expected(rows, shie_col).get(k, [])
        if not tgt:
            skips.append("C %s 基准无客体 %s，SKIP" % (p, k))
            continue
        body_rows = [L[i] for i in range(a + 2, b) if cells(L[i])]
        target = col_targets(body_rows, len(tgt[0]))
        idx = [i for i in range(a + 2, b) if crime_of(L[i]) == ZUI]
        old_idx = [i for i in range(a + 2, b) if crime_of(L[i]) == OLD_ZUI_C]
        if idx:
            assert idx == list(range(idx[0], idx[0] + len(idx))), "略人行不连续 " + p
            old = [L[i] for i in idx]
            cur = [cells(o) for o in old]
            if cur == tgt:
                new = list(old)
            elif len(old) == len(tgt):
                new = [substitute(o, v) for o, v in zip(old, tgt)]
            else:
                new = [old[j] if j < len(old) and cells(old[j]) == tgt[j] else flow_mkline(tgt[j], target)
                       for j in range(len(tgt))]
            plan.setdefault(p, []).append({"k": k, "title": title, "kind": "repair", "idx": idx, "new": new, "ins": len(tgt)})
        elif old_idx:
            assert old_idx == list(range(old_idx[0], old_idx[0] + len(old_idx))), "略（卖）行不连续 " + p
            pos = old_idx[-1] + 1
            ins = [flow_mkline(v, target) for v in tgt]
            block = [""] + ins if pos < len(L) and not cells(L[pos]) else [""] + ins + [""]
            plan.setdefault(p, []).append({"k": k, "title": title, "kind": "insert", "pos": pos, "block": block, "ins": len(tgt)})
        else:
            maxf = max(float(v[-1]) for v in tgt)
            groups, cur = [], []
            for i in range(a + 2, b):
                if cells(L[i]):
                    if cur and i != cur[-1] + 1:
                        groups.append(cur)
                        cur = []
                    cur.append(i)
            if cur:
                groups.append(cur)
            nxt = next((g[0] for g in groups if float(cells(L[g[0]])[-1]) > maxf), None)
            ins = [flow_mkline(v, target) for v in tgt]
            if nxt is not None:
                plan.setdefault(p, []).append({"k": k, "title": title, "kind": "insert", "pos": nxt, "block": ins + [""], "ins": len(tgt)})
            else:
                plan.setdefault(p, []).append({"k": k, "title": title, "kind": "insert", "pos": b, "block": [""] + ins, "ins": len(tgt)})
    return plan, skips


def peek(p):
    """宽容读取（供全树扫描）：容忍 BOM 与混合换行。"""
    b = open(full(p), "rb").read()
    return b.decode("utf-8-sig").replace(CRLF, "\n").split("\n")


def leftovers(plan_b, plan_c):
    out = []
    known = set(plan_b) | set(plan_c)
    for root, tag in ((BTAB, "B"), (CTAB, "C")):
        for dirpath, _d, files in os.walk(os.path.join(ROOT, root)):
            for fn in files:
                if not fn.endswith(".xml"):
                    continue
                p = os.path.relpath(os.path.join(dirpath, fn), ROOT).replace(os.sep, "/")
                if p not in known and any(crime_of(l) for l in peek(p)):
                    out.append(tag + " " + p)
    return out


# ---------- 三个动作 ----------
def plan():
    rows = baseline()
    bp, bs = b_plan(rows)
    cp, cs = c_plan(rows)
    print("基准 %s 单表：%d 行 / %d 客体（罪行严格写作「%s」；略（卖）行零触碰）" %
          (BASE, len(rows), len(set(r[0] for r in rows)), ZUI))
    for s in bs + cs:
        print("SKIP", s)
    for p, blocks in bp.items():
        L = read(p)
        for d in blocks:
            if d["kind"] == "repair":
                cur = [L[i] for i in d["idx"]]
                same = cur == d["new"]
                print("== B [%s] %s：%s" % (d["pen"], p, "已一致" if same else "%d→%d 行" % (len(cur), len(d["new"]))))
                if not same:
                    for l in cur:
                        print("  -", show(l))
                    for l in d["new"]:
                        print("  +", show(l))
            else:
                print("== B [%s] %s：插入 %d 行 @ 行%d（%s 之后）" %
                      (d["pen"], p, len(d["block"]), d["pos"] + 1, show(L[d["pos"] - 1]) if d["pos"] else "表首"))
                for l in d["block"]:
                    print("  +", show(l))
    for p, blocks in cp.items():
        L = read(p)
        for d in blocks:
            if d["kind"] == "repair":
                cur = [L[i] for i in d["idx"]]
                same = cur == d["new"]
                print("== C %s「%s」：%s" % (p, d["title"], "已一致" if same else "%d→%d 行" % (len(cur), len(d["new"]))))
                if not same:
                    for l in cur:
                        print("  -", show(l))
                    for l in d["new"]:
                        print("  +", show(l))
            else:
                print("== C %s「%s」：插入 %d 行 @ 行%d（%s 之后）" %
                      (p, d["title"], len(d["block"]), d["pos"] + 1, show(L[d["pos"] - 1])))
                for l in d["block"]:
                    print("  +", show(l))


def apply():
    rows = baseline()
    if git_status(BASE):
        print("注意：基准有未提交改动，按工作区现态同步")
    bp, bs = b_plan(rows)
    cp, cs = c_plan(rows)
    for s in bs + cs:
        print("SKIP", s)
    targets = list(bp) + list(cp)
    for p in targets:
        assert git_status(p) == b"", "目标文件有未提交改动，先提交或还原: " + p
    for p, blocks in bp.items():
        L = read(p)
        for d in sorted(blocks, key=lambda d: d.get("idx", [d.get("pos", 0)])[0] if d["kind"] == "repair" else d["pos"], reverse=True):
            if d["kind"] == "repair":
                idx, new = d["idx"], d["new"]
                cur = [L[i] for i in idx]
                if cur == new:
                    print("B 无改动", p)
                    continue
                L = L[:idx[0]] + new + L[idx[-1] + 1:]
                print("B [%s] %d→%d 行" % (d["pen"], len(cur), len(new)), p)
            else:
                L = L[:d["pos"]] + d["block"] + L[d["pos"]:]
                print("B [%s] 插入 %d 行" % (d["pen"], d["ins"]), p)
        write(p, L)
    for p, blocks in cp.items():
        L = read(p)
        for d in sorted(blocks, key=lambda d: d.get("idx", [d.get("pos", 0)])[0] if d["kind"] == "repair" else d["pos"], reverse=True):
            if d["kind"] == "repair":
                idx, new = d["idx"], d["new"]
                cur = [L[i] for i in idx]
                if cur == new:
                    continue
                L = L[:idx[0]] + new + L[idx[-1] + 1:]
                print("C %s「%s」 %d→%d 行" % (p, d["title"], len(cur), len(new)))
            else:
                L = L[:d["pos"]] + d["block"] + L[d["pos"]:]
                print("C %s「%s」插入 %d 行" % (p, d["title"], d["ins"]))
        write(p, L)


def verify():
    rows = baseline()
    bp, bs = b_plan(rows)
    cp, cs = c_plan(rows)
    for s in bs + cs:
        print("SKIP", s)
    nb = nc = 0
    for p, blocks in bp.items():
        L, H = read(p), head(p)
        hcrime = [l for l in H if crime_of(l)]
        for d in blocks:
            assert d["kind"] == "repair", "B %s 应为修复态（先 apply）" % p
            cur = [L[i] for i in d["idx"]]
            assert cur == d["new"], "B 块落后于基准（先 apply）: " + p
            assert L[d["idx"][0] - 1] == "" and L[d["idx"][-1] + 1] == "", "略人组空行分隔缺失 " + p
            nb += len(cur)
        gold_old = [l for l in hcrime if crime_of(l) == OLD_ZUI_B]
        now_old = [l for l in L if crime_of(l) == OLD_ZUI_B]
        assert now_old == gold_old, "略（卖）人 行被改（应零触碰）: " + p
        keep = [l for l in L if not crime_of(l) and cells(l)]
        keep_h = [l for l in H if not crime_of(l) and cells(l)]
        assert keep == keep_h, "非目标行被改 " + p
        print("B OK", p, sum(len(d["new"]) for d in blocks), "行（略（卖）人 %d 行零触碰）" % len(now_old))
    for p, blocks in cp.items():
        L, H = read(p), head(p)
        hcrime = [l for l in H if crime_of(l)]
        for d in blocks:
            assert d["kind"] == "repair", "C %s 应为修复态（先 apply）" % p
            cur = [L[i] for i in d["idx"]]
            assert cur == d["new"], "C 块落后于基准（先 apply）: " + p
            assert L[d["idx"][0] - 1] == "" and L[d["idx"][-1] + 1] == "", "略人块空行分隔缺失 " + p
            nc += len(cur)
        gold_old = [l for l in hcrime if crime_of(l) == OLD_ZUI_C]
        now_old = [l for l in L if crime_of(l) == OLD_ZUI_C]
        assert now_old == gold_old, "略（卖） 行被改（应零触碰）: " + p
        keep = [l for l in L if not crime_of(l) and cells(l)]
        keep_h = [l for l in H if not crime_of(l) and cells(l)]
        assert keep == keep_h, "非目标行被改 " + p
        print("C OK", p, "（略（卖） %d 行零触碰）" % len(now_old), "；".join("%s %d 行" % (d["title"], len(d["new"])) for d in blocks))
    lb = leftovers(bp, cp)
    assert not lb, "存在未纳入目标的略人/略（卖）行: %r" % lb
    n_rows = len(rows)
    print("VERIFY OK：基准 %d 行 ↔ B %d 行（12 刑罚文件）↔ C %d 行（6 客体文件）1:1；略（卖）行与非目标行均==HEAD" % (n_rows, nb, nc))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "plan":
        plan()
    elif cmd == "apply":
        apply()
    elif cmd == "verify":
        verify()
    else:
        print(__doc__)
        raise SystemExit(2)


if __name__ == "__main__":
    try:
        main()
    except AssertionError as e:
        print("FAIL:", e)
        raise SystemExit(1)
