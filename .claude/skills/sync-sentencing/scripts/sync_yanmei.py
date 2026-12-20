# -*- coding: utf-8 -*-
"""sync_yanmei.py —— 厌魅／诅咒 全链路同步（sync-sentencing 可复用脚本）

以罪刑表 `src/附录/3-罪刑表/7-贼盗律/264.1-厌魅.xml`、`264.2-诅咒.xml` 双表文件的下表
（表头 客体|情节|法定刑|十恶|法条 的明细表；上表矩阵不读不改）为基准，逐罪重写两处投影的
该罪块（其余行零改动）。两罪链路同构——同情节档、同法条、同 C 落点文件，仅基准文件与
十恶词表不同（用户定：诅咒与厌魅完全一致、仅十恶无「不道」）：

- B `src/附录/4-量刑表`：段形 `客体（情节）`（情节逐字照基准、全部显式）；
  同刑罚文件内 同客体+同十恶+同法条 并为一行，格内各段按基准行序以字面 `\\n`
  分行；块内行序＝基准行序；刑罚文件按 法定刑（去「皆」前缀）按文件名自动定位。
- C `src/附录/5-尊卑相犯`：文件内该罪块＝该客体（合并客体文件取各行集全等的行）
  的基准行集，一行对一行。落盘策略（保形、幂等）：格值全同→原行字节保留；
  行数相同只换值→旧行非空槽位替换（Tab 骨架原样）；行数变化→按旧块列起点
  众数流式重建（对齐为报告级）。
  CFILES 值支持两形：列表形 [客体…]（整文件单块）；字典形 {客体: 主体表标题}
  （add_mousha_beiyu 拆分链登记，如 子女-.xml 双主体表「父母对子女的犯罪」等），
  按标题唯一定位各表内该罪块逐表镜像。

用法（仓库根执行）：
  python .claude/skills/sync-sentencing/scripts/sync_yanmei.py plan    [--zui 厌魅|诅咒]
  python .claude/skills/sync-sentencing/scripts/sync_yanmei.py apply   [--zui 厌魅|诅咒]  # 落盘（目标文件须无未提交改动）
  python .claude/skills/sync-sentencing/scripts/sync_yanmei.py verify  [--zui 厌魅|诅咒]  # 校验（落盘==目标、基准行↔段 1:1、非目标行==HEAD）
  缺省 --zui 两罪依次处理（厌魅→诅咒）；任一罪 FAIL 则退出码 1。
  两罪同批处理时：apply 的未提交检查放行本进程刚落盘的文件；verify 的「非目标行==HEAD」
  只比对两罪块以外的行（各罪块由该罪自己的 verify 对基准校验）。

基准变更（加客体/改值/排序）后直接重跑 plan → apply → verify 即可。
B/C 无既有该罪块的客体标 SKIP——插入位置需人工定、脚本不新建文件
（新建 5-尊卑相犯 客体文件须用户显式授权，建好后把路径登记进 CFILES）。
"""
import os
import re
import subprocess
import sys
from collections import Counter, OrderedDict

sys.stdout.reconfigure(encoding="utf-8")

TAB = "\t"
CRLF = "\r\n"
SEP = "\\n"  # 单元格内字面 \n（两个字符）
TW = 4       # Tab 制表宽（列起点按 4 格进位）

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
# 罪行配置：罪行 -> (基准文件, 基准出现过的十恶值)。两罪同构，仅这两项不同；
# 十恶出现词外值时先人工确认再登记。当前罪行由 use() 切换（命令行 --zui 选定）
CRIMES = OrderedDict([
    ("厌魅", ("src/附录/3-罪刑表/7-贼盗律/264.1-厌魅.xml", ["-", "不道", "不道\\n不睦", "不道\\n恶逆", "不道\\n不孝", "不孝"])),
    ("诅咒", ("src/附录/3-罪刑表/7-贼盗律/264.2-诅咒.xml", ["-", "不睦", "恶逆", "不孝"])),
])
ZUI = "厌魅"  # 当前罪行
BASE = CRIMES[ZUI][0]
BTAB = "src/附录/4-量刑表"
CTAB = "src/附录/5-尊卑相犯"
HDR = ["客体", "*", "情节", "法定刑", "十恶", "法条"]
# 2026-12-20 用户裁罪刑表拆两列：第一列裸客体、第二列 主体+本罪+客体（父母厌魅子/父母诅咒子；单主体 *）
# 厌魅/诅咒 的情节词表（组内固定序）；出现词外语义时先改这里并人工确认
STAGES = ["意图杀人", "意图杀人致伤", "意图杀人致死",
          "意图致人疾苦", "意图致人疾苦致伤", "意图致人疾苦致死", "为求爱媚"]
SHIE_OK = CRIMES[ZUI][1]
FATIAO = "264"
LADDER = ["笞一十", "笞二十", "笞三十", "笞四十", "笞五十",
          "杖六十", "杖七十", "杖八十", "杖九十", "杖一百",
          "徒一年", "徒一年半", "徒二年", "徒二年半", "徒三年",
          "流二千里", "流二千五百里", "流三千里", "绞", "斩"]
PEN_OK = set(LADDER) | {"皆" + x for x in LADDER} | {"无罪", "×"}

# C 落点：相对 CTAB 的文件路径 -> 该文件承载的基准客体（合并客体文件列多个，
# 要求各客体行集全等）。新客体建文件后在此登记（新建须用户显式授权）。
CFILES = OrderedDict([
    ("5-官贵/1-乘舆.xml", ["乘舆"]),
    ("5-官贵/2-皇太子.xml", ["皇太子"]),
    ("1-凡人.xml", ["凡人"]),
    ("2-亲属/1-父母子女/1-父母/-.xml", ["父母"]),
    ("2-亲属/2-夫妻/1-夫/1-（妻犯）夫.xml", ["夫"]),
    ("2-亲属/3-期亲/1-期亲尊长/-.xml", ["期亲尊长"]),
    ("2-亲属/3-期亲/1-期亲尊长/1-期亲尊属/1-祖父母、曾祖父母、高祖父母.xml", ["祖父母"]),
    ("2-亲属/3-期亲/1-期亲尊长/1-期亲尊属/2-伯叔父母、姑/-.xml", ["伯叔父母、姑"]),
    ("2-亲属/3-期亲/1-期亲尊长/1-期亲尊属/3-夫之父母.xml", ["夫之父母"]),
    ("4-故夫/1-故夫之祖父母、父母.xml", ["故夫之祖父母、父母"]),
    ("2-亲属/3-期亲/1-期亲尊长/2-期亲兄姊/1-兄姊.xml", ["兄姊"]),
    ("2-亲属/3-期亲/2-期亲卑幼/1-期亲卑属/1-兄弟之子（女）/-.xml", ["兄弟之子"]),
    ("2-亲属/4-大功/1-大功尊长/2-大功尊属/1-夫之祖父母、夫之曾祖父母、夫之高祖父母.xml", ["夫之祖父母"]),
    ("2-亲属/5-小功/1-小功尊长/2-小功尊属/外祖父母.xml", ["外祖父母"]),
    ("2-亲属/6-缌麻/1-缌麻尊长/-.xml", ["缌麻尊长"]),
    ("3-良贱/2-主人/2-主人之期亲.xml", ["主人之期亲"]),
    ("3-良贱/2-主人/4-主人之小功亲/1-主人之外祖父母.xml", ["主人之外祖父母"]),
    ("3-良贱/5-旧主.xml", ["旧主"]),
    ("2-亲属/1-父母子女/2-子女/-.xml", {"（父母谋杀）子": "父母对子女的犯罪", "（嫡母、继母、慈母、养父母谋杀）子": "嫡母、继母、慈母、养父母对子女的犯罪"}),
    ("2-亲属/4-大功/2-大功卑幼/1-大功卑属/1-孙（女）、曾孙（女）、玄孙（女）/-.xml", ["孙"]),
    ("2-亲属/3-期亲/2-期亲卑幼/2-期亲弟妹/1-弟妹.xml", ["弟妹"]),
    ("2-亲属/5-小功/2-小功卑幼/1-兄弟之孙（女）.xml", ["兄弟之孙"]),
    ("2-亲属/6-缌麻/2-缌麻卑幼/1-外孙（女）.xml", ["外孙"]),
    ("2-亲属/4-大功/2-大功卑幼/2-大功弟妹/1-从父弟妹.xml", ["从父弟妹"]),
    ("2-亲属/5-小功/2-小功卑幼/2-从父兄弟之子（女）.xml", ["从父兄弟之子"]),
    ("2-亲属/6-缌麻/2-缌麻卑幼/2-从父兄弟之孙（女）.xml", ["从父兄弟之孙"]),
    ("2-亲属/4-大功/2-大功卑幼/-.xml", ["大功卑幼"]),
    ("2-亲属/5-小功/2-小功卑幼/-.xml", ["小功卑幼"]),
    ("2-亲属/6-缌麻/2-缌麻卑幼/-.xml", ["缌麻卑幼"]),
])
CFILES = OrderedDict((os.path.join(CTAB, k).replace(os.sep, "/"), v) for k, v in CFILES.items())

# 不动文件（按用户先例保留的旧形，如 4 列通配表；verify 断言与 HEAD 逐字节一致）
UNTOUCHED = [os.path.join(CTAB, "3-良贱/2-主人/1-主人.xml").replace(os.sep, "/")]
# 本进程 apply 已落盘的目标文件：同批多罪依次处理时，前一罪的写入不算「未提交改动」
WRITTEN = set()


# ---------- 基础 ----------
def full(p):
    return os.path.join(ROOT, p)


def use(zui):
    """切换当前罪行：基准文件与十恶词表随之切换。"""
    global ZUI, BASE, SHIE_OK
    ZUI = zui
    BASE, SHIE_OK = CRIMES[zui]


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


def peek(p):
    """宽容读取（供全树扫描）：容忍 BOM 与混合换行，不查编码规范。"""
    b = open(full(p), "rb").read()
    return b.decode("utf-8-sig").replace(CRLF, "\n").split("\n")


def git_status(p):
    return subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--", p],
                          capture_output=True).stdout.strip()


def cells(line):
    return [c.strip() for c in line.split(TAB) if c.strip()]


def is_ym(line):
    return line.split(TAB)[0].strip().startswith(ZUI)


def is_other(line):
    """本脚本管辖的另一罪的行：其块由该罪自己的 verify 负责，不计入本罪的非目标行比对。"""
    first = line.split(TAB)[0].strip()
    return any(first.startswith(z) for z in CRIMES if z != ZUI)


def nontarget(lines):
    """非目标行＝既非本罪、也非本脚本另一罪的行。"""
    return [l for l in lines if not is_ym(l) and not is_other(l)]


def pen(s):
    return s[1:] if s.startswith("皆") else s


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
    """流式重建行（≥1 Tab 分隔；不足 target 时补 Tab，允许超宽越位）。
    仅用于行数变化时的整块重建；对齐为报告级（老式多 Tab 文件惯例）。"""
    s, pos = "", 0
    for i, v in enumerate(vals):
        s += v
        pos += dw(v)
        if i < len(vals) - 1:
            while pos < target[i + 1]:
                s += TAB
                pos = adv(pos)
            s += TAB
            pos = adv(pos)
    return s


def substitute(line, vals):
    """把新格值替换进旧行的非空槽位，保留整行 Tab 骨架（列几何零漂移）。"""
    toks = line.split(TAB)
    slots = [i for i, t in enumerate(toks) if t.strip()]
    assert len(slots) == len(vals), "槽位数不符: %r" % (slots,)
    for i, v in zip(slots, vals):
        toks[i] = v
    return TAB.join(toks)


def show(line):
    return line.replace(TAB, "<T>").replace(SEP, "⏎")


# ---------- 基准 ----------
def baseline():
    L = read(BASE)
    blks, i = [], 0
    while i < len(L):
        if L[i].startswith("<x-table"):
            j = next(k for k in range(i, len(L)) if L[k].startswith("</x-table"))
            blks.append((i, j))
            i = j + 1
        else:
            i += 1
    # 双表文件：按表头选明细表（上表矩阵 客体×情节 转置形不在本脚本范围，不读不改）
    det = [b for b in blks if cells(L[b[0] + 1]) == HDR]
    assert len(det) == 1, "明细表唯一: %d" % len(det)
    i0, j0 = det[0]
    raw = [cells(l) for l in L[i0 + 2:j0]]
    assert raw and all(len(r) == 6 for r in raw), "基准行列数异常（拆两列 6 格）"
    rows = []
    for r in raw:
        if r[1] == "*":
            k = r[0]
        else:
            tail = ZUI + r[0]
            assert r[1].endswith(tail), "第二列词形异常（应为主体+%s+客体 或 *）: " % ZUI + "/".join(r[:2])
            k = "（%s谋杀）%s" % (r[1][:-len(tail)], r[0])
        rows.append([k] + r[2:])
    assert rows and all(len(r) == 5 for r in rows), "基准行列数异常"
    assert len(set((r[0], r[1]) for r in rows)) == len(rows), "基准 (客体,情节) 有重复"
    seen_k, cur = [], None
    for r in rows:
        assert r[1] in STAGES, "情节词外: " + r[1]
        assert r[3] in SHIE_OK, "十恶词外: " + r[3]
        assert r[2] in PEN_OK, "法定刑词外: " + r[2]
        assert r[4] == FATIAO, "法条异常: " + r[4]
        if r[0] != cur:
            assert r[0] not in seen_k, "客体块不连续: " + r[0]
            seen_k.append(r[0])
            cur = r[0]
    cur_k, last = None, -1
    for r in rows:
        if r[0] != cur_k:
            cur_k, last = r[0], -1
        i = STAGES.index(r[1])
        assert i > last, "组内情节序违例: %s %s" % (r[0], r[1])
        last = i
    return rows


def discover_bfiles():
    """4-量刑表 刑罚文件自动定位：文件名去数字前缀 == 刑罚名（如 4-流二千里.xml→流二千里）。"""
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
def b_plan(rows):
    bfiles = discover_bfiles()
    by_pen = OrderedDict()
    for r in rows:
        by_pen.setdefault(pen(r[2]), []).append(r)
    plan, skips = OrderedDict(), []
    for name, rs in by_pen.items():
        p = bfiles.get(name)
        if p is None:
            skips.append("B 无刑罚文件「%s」，%d 行基准 SKIP" % (name, len(rs)))
            continue
        groups = OrderedDict()
        for k, q, x, e, f in rs:
            groups.setdefault((k, e, f), []).append(k + "（" + q + "）")
        new = [TAB.join([ZUI, SEP.join(v), k[1], k[2]]) for k, v in groups.items()]
        L = read(p)
        idx = [i for i, l in enumerate(L) if is_ym(l)]
        if not idx:
            skips.append("B %s 无既有%s块，%d 行 SKIP（插入位置需人工定）" % (p, ZUI, len(rs)))
            continue
        assert idx == list(range(idx[0], idx[0] + len(idx))), ZUI + "行不连续 " + p
        plan[p] = {"pen": name, "idx": idx, "new": new, "segs": len(rs)}
    return plan, skips


def table_spans(L, p):
    a0 = [i for i, l in enumerate(L) if l.startswith("<x-table")]
    b0 = [i for i, l in enumerate(L) if l.startswith("</x-table")]
    assert len(a0) == len(b0) and a0, "x-table 未闭合或缺失 " + p
    return list(zip(a0, b0))


def table_title(line):
    m = re.search(r'title="([^"]*)"', line)
    return m.group(1) if m else ""


def c_fit(old, tgt5):
    """保形幂等落新行：格值全同→原行字节保留；同行数→槽位替换；行数变→流式重建。"""
    cur_cells = [cells(o) for o in old]
    if cur_cells == tgt5:
        return list(old)
    if len(old) == len(tgt5):
        return [substitute(o, v) for o, v in zip(old, tgt5)]
    target = []
    for c in range(5):
        col = Counter(starts(o)[c] for o in old)
        best = max(col.values())
        target.append(min(v for v, n in col.items() if n == best))
    return [flow_mkline(v, target) for v in tgt5]


def c_plan(rows):
    byk = {}
    for r in rows:
        byk.setdefault(r[0], []).append(tuple(r[1:]))
    plan, skips = OrderedDict(), []

    def plan_block(p, k, title, tgt5, L):
        if title is None:
            idx = [i for i, l in enumerate(L) if is_ym(l)]
        else:
            hit = [ab for ab in table_spans(L, p) if table_title(L[ab[0]]) == title]
            assert len(hit) == 1, "C 主体表「%s」未唯一定位: %s @ %s" % (title, k, p)
            a, b = hit[0]
            idx = [i for i in range(a + 2, b) if is_ym(L[i])]
        if not idx:
            skips.append("C %s%s 无既有%s块，%d 行 SKIP（插入位置需人工定）"
                         % (p, "「%s」" % title if title else "", ZUI, len(tgt5)))
            return None
        assert idx == list(range(idx[0], idx[0] + len(idx))), ZUI + "行不连续 " + p
        old = [L[i] for i in idx]
        assert all(len(cells(o)) == 5 for o in old), "既有%s行列数异常 " % ZUI + p
        return {"k": k, "title": title, "idx": idx, "new": c_fit(old, tgt5)}

    for p, ks in CFILES.items():
        if isinstance(ks, dict):
            # 字典形（add_mousha_beiyu 拆分链登记）：客体 -> 主体表标题，逐表镜像
            missing = [k for k in ks if not byk.get(k)]
            if missing:
                skips.append("C %s 基准无客体 %s，SKIP" % (p, "/".join(missing)))
                continue
            L = read(p)
            blocks_p = []
            for k, title in ks.items():
                tgt5 = [list((ZUI,) + t) for t in byk[k]]
                blk = plan_block(p, k, title, tgt5, L)
                if blk:
                    blocks_p.append(blk)
            if blocks_p:
                plan[p] = {"ks": ks, "blocks": blocks_p}
            continue
        sets = [byk.get(k, []) for k in ks]
        missing = [k for k, s in zip(ks, sets) if not s]
        if missing:
            skips.append("C %s 基准无客体 %s，SKIP" % (p, "/".join(missing)))
            continue
        if len(sets) > 1:
            assert all(s == sets[0] for s in sets), "合并客体文件行集不一致 " + p
        tgt5 = [list((ZUI,) + t) for t in sets[0]]
        L = read(p)
        blk = plan_block(p, ks[0], None, tgt5, L)
        if blk:
            plan[p] = {"ks": ks, "blocks": [blk]}
    return plan, skips


def leftovers(plan_b, plan_c):
    out = []
    for root, known, tag in ((BTAB, set(plan_b), "B"), (CTAB, set(plan_c) | set(UNTOUCHED), "C")):
        for dirpath, _d, files in os.walk(os.path.join(ROOT, root)):
            for fn in files:
                if not fn.endswith(".xml"):
                    continue
                p = os.path.relpath(os.path.join(dirpath, fn), ROOT).replace(os.sep, "/")
                if p not in known and any(is_ym(l) for l in peek(p)):
                    out.append(tag + " " + p)
    return out


# ---------- 三个动作 ----------
def plan():
    rows = baseline()
    bp, bs = b_plan(rows)
    cp, cs = c_plan(rows)
    print("基准 %s：%d 行 / %d 客体" % (BASE, len(rows), len(set(r[0] for r in rows))))
    for s in bs + cs:
        print("SKIP", s)
    for p, d in bp.items():
        L = read(p)
        cur = [L[i] for i in d["idx"]]
        same = cur == d["new"]
        print("== B [%s] %s：%s" % (d["pen"], p, "已一致" if same else
                                    "%d→%d 行 / %d 段" % (len(cur), len(d["new"]), d["segs"])))
        if not same:
            for l in cur:
                print("  -", show(l))
            for l in d["new"]:
                print("  +", show(l))
    for p, d in cp.items():
        L = read(p)
        for blk in d["blocks"]:
            cur = [L[i] for i in blk["idx"]]
            same = cur == blk["new"]
            tag = "%s「%s」" % (p, blk["title"]) if blk["title"] else p
            print("== C %s：%s" % (tag, "已一致" if same else "%d→%d 行（列起点沿用既有行）" % (len(cur), len(blk["new"]))))
            if not same:
                for l in cur:
                    print("  -", show(l))
                for l in blk["new"]:
                    print("  +", show(l))
    covered = set()
    for ks in CFILES.values():
        covered |= set(ks)
    missing = [k for k in dict.fromkeys(r[0] for r in rows) if k not in covered]
    if missing:
        print("C 侧无文件的客体（未建，新建须授权）:", " / ".join(missing))
    print("UNTOUCHED（按先例保留）:", ", ".join(UNTOUCHED))


def apply():
    rows = baseline()
    if git_status(BASE):
        print("注意：基准有未提交改动，按工作区现态同步")
    bp, bs = b_plan(rows)
    cp, cs = c_plan(rows)
    for s in bs + cs:
        print("SKIP", s)
    for p in list(bp) + list(cp):
        assert git_status(p) == b"" or p in WRITTEN, "目标文件有未提交改动，先提交或还原: " + p
    for p, d in bp.items():
        L = read(p)
        cur = [L[i] for i in d["idx"]]
        if cur == d["new"]:
            print("B 无改动", p)
            continue
        write(p, L[:d["idx"][0]] + d["new"] + L[d["idx"][-1] + 1:])
        WRITTEN.add(p)
        print("B [%s] %d→%d 行 / %d 段" % (d["pen"], len(cur), len(d["new"]), d["segs"]), p)
    for p, d in cp.items():
        L = read(p)
        for blk in reversed(d["blocks"]):  # 倒序落盘：后块行号不受前块行数变化影响
            cur = [L[i] for i in blk["idx"]]
            if cur == blk["new"]:
                continue
            L = L[:blk["idx"][0]] + blk["new"] + L[blk["idx"][-1] + 1:]
            write(p, L)
            WRITTEN.add(p)
            tag = "%s「%s」" % (p, blk["title"]) if blk["title"] else p
            print("C %d→%d 行" % (len(cur), len(blk["new"])), tag)


def verify():
    rows = baseline()
    need = {(r[0], r[1]): (r[2], r[3], r[4]) for r in rows}
    bp, bs = b_plan(rows)
    cp, cs = c_plan(rows)
    for s in bs + cs:
        print("SKIP", s)
    used = Counter()
    for p, d in bp.items():
        L, H = read(p), head(p)
        cur = [L[i] for i in d["idx"]]
        assert cur == d["new"], "B 块落后于基准（先 apply）: " + p
        assert nontarget(L) == nontarget(H), "非%s行被改 " % ZUI + p
        for l in cur:
            c = cells(l)
            assert len(c) == 4 and c[0] == ZUI, "列数异常 " + p
            for sgm in c[1].split(SEP):
                m = re.fullmatch("(.+)（(.+)）", sgm)
                assert m, "段形违例: " + sgm
                key = (m.group(1), m.group(2))
                assert key in need, "段不在基准: " + sgm
                x, e, f = need[key]
                assert pen(x) == d["pen"], "段落错刑罚文件: " + sgm + " @" + d["pen"]
                assert c[2] == e and c[3] == f, "十恶/法条不符基准: " + sgm
                used[key] += 1
        print("B OK", p, len(cur), "行")
    assert used and all(used[k] == 1 for k in need), \
        "基准行↔段非 1:1: %r" % [k for k in need if used[k] != 1]
    byk = {}
    for r in rows:
        byk.setdefault(r[0], []).append(tuple(r[1:]))
    for p, d in cp.items():
        L, H = read(p), head(p)
        for blk in d["blocks"]:
            cur = [L[i] for i in blk["idx"]]
            assert cur == blk["new"], "C 块落后于基准（先 apply）: " + p
            got = [tuple(cells(l)) for l in cur]
            assert got == [(ZUI,) + t for t in byk[blk["k"]]], "C 行集 != 基准 " + p
            print("C OK", p, blk["title"] or "", len(cur), "行")
        assert nontarget(L) == nontarget(H), "非%s行被改 " % ZUI + p
    for p in UNTOUCHED:
        assert read(p) == head(p), "UNTOUCHED 文件被改 " + p
        print("UNTOUCHED OK", p)
    lb = leftovers(bp, cp)
    assert not lb, "存在未纳入目标的%s行: %r" % (ZUI, lb)
    print("VERIFY OK [%s]：基准 %d 行 ↔ B 段 1:1 ↔ C 行 1:1；非目标行与 UNTOUCHED 均==HEAD" % (ZUI, len(rows)))


def main():
    args = sys.argv[1:]
    zui = None
    if "--zui" in args:
        i = args.index("--zui")
        zui = args[i + 1] if i + 1 < len(args) else ""
        del args[i:i + 2]
    cmd = args[0] if args else ""
    if cmd not in ("plan", "apply", "verify"):
        print(__doc__)
        raise SystemExit(2)
    assert zui is None or zui == "全部" or zui in CRIMES, "--zui 须为 " + " / ".join(CRIMES) + " / 全部"
    crimes = list(CRIMES) if zui in (None, "全部") else [zui]
    act = {"plan": plan, "apply": apply, "verify": verify}[cmd]
    failed = False
    for z in crimes:  # 逐罪处理：切换罪行后各动作只认该罪的行
        print("#### %s" % z)
        use(z)
        try:
            act()
        except AssertionError as e:
            print("FAIL [%s]: %s" % (z, e))
            failed = True
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    try:
        main()
    except AssertionError as e:
        print("FAIL:", e)
        raise SystemExit(1)
