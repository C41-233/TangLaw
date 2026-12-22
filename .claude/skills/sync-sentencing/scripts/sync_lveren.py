# -*- coding: utf-8 -*-
"""sync_lveren.py —— 292-拐卖人（略人／和诱人／卖人）全链路同步（sync-sentencing 可复用脚本）

以罪刑表 `292-拐卖人/` 下**合并单表**（title 缺省或罪名，表头 客体|情节|法定刑|法条，
情节列＝（罪前缀）目的（状态）复合词形）为基准：
- 略人  ← `1-略人.xml`（2026-12-21 用户定为略人基准）
- 和诱人 ← `2-和诱人.xml`（2026-12-21 用户定为和诱人基准）
- 卖人 ← `3-卖人.xml`（2026-12-21 合并 691a48a6＋法条改定 448a72cc；**罪名＝卖人**
  〔用户再强调〕；2026-12-22 手段归一 b3f36460：`4-和同相卖人.xml` 删除，和同相卖 36 行
  以（和同相卖）前缀作为与（略卖）/（和诱卖）**同位阶手段**并入——114 行＝每客体组内
  略卖→和诱卖→和同相卖）：情节列＝三消歧前缀＋目的（状态）〔用户指定词形
  「（略卖）为奴婢（既遂）」〕，前缀随行保留——C 情节列逐字镜像含前缀，B 情形列＝
  前缀＋客体（目的）（状态）＝（略卖）凡人（为奴婢）（既遂）式、罪行列＝卖人；
  和同相卖 行状态词＝已售/未售、法定刑律文「皆」＝刑罚组成部分〔2026-12-21 用户裁
  「皆是刑罚的一部分，必须加回」〕，存于基准与 C 镜像；B 刑罚文件值列＝刑名本身
  无「皆」位，按剥皆刑名映射文件。
  插入锚 B=b_after（和诱人 组后）→b_next（殴打 组前）、C=c_next（殴打 块前）→法条序兜底；
  族序＝基准表文件序 略人→和诱人→卖人（`reorder` 动作强制，2026-12-21 用户裁
  「这4个罪本身的顺序 按照 基准表的顺序」）。
`purge` 动作（2026-12-21 用户令）：删除历史合称行 略（卖）人/和诱（卖）人（B）与
略（卖）/和诱（卖）（C）——已被 略人/和诱人 严名行取代；已清，全树零残留。
`absorb` 动作（2026-12-22 用户令「将和同相卖作为与略卖、和诱卖同位阶的手段并入卖人」）：
删除独立罪「和同相卖人」旧行（B 9 刑罚文件 36 行）与旧块（C 6 客体文件 36 行）——
被 卖人（和同相卖）前缀行取代；整块删除并清一侧相邻空行，断言全树零残留。
略人／和诱人：罪行严格写作「略人」／「和诱人」（2026-12-21 用户两裁）。

- B `src/附录/4-量刑表`：情形词形＝前缀＋客体（目的）（状态）**全状态显式**（2026-12-21
  用户裁「必须以基准表逐行一致，不多不少，每行逐字一致 仅允许括号方式不同」——
  既遂/已售 亦不省略、目的不脱、同值不并档，与基准行 1:1）；客体直用基准词形
  （他人部曲——2026-12-22 用户裁改名，原投影词形 凡人之部曲 废）；
  十恶恒 -；组内行序＝客体rank→基准行现序〔2026-12-21 用户裁「先客体顺序 后基准表
  顺序」，历史 目的→状态→客体 组序作废〕。
  插入位＝既有组之后/就地修复；无组时 b_after（和诱人）→b_next（殴打）兜底锚。
- C `src/附录/5-尊卑相犯`：其余列逐行镜像基准（情节含前缀/（既遂）/（已售）逐字保留）；
  列数随该表表头（4 列无十恶／5 列十恶＝-）。插入位＝c_next（殴打 块前，无则按法条序
  插下一罪组之前；组末则追加）。
- 落点 CFILES＝1-凡人.xml「对凡人的犯罪」＋ 3-良贱/3-部曲（部曲妻、客女）/
  2-他人部曲（部曲妻、客女） 下 5 文件（部曲→「良人对他人部曲的犯罪」表、其余单表
  「对X的犯罪」）。落盘保形幂等：值面全同→原行字节保留；同行数只换值→槽位替换；
  新增行按该表列起点众数流式制表对齐（C 表现态老式 Tab 骨架非 v4 空格对齐，勿跑
  align 强改）。

用法（仓库根执行）：
  python .claude/skills/sync-sentencing/scripts/sync_lveren.py plan [--zui 略人|和诱人|卖人]
  python .claude/skills/sync-sentencing/scripts/sync_lveren.py apply [--zui 略人|和诱人|卖人]
  python .claude/skills/sync-sentencing/scripts/sync_lveren.py verify [--zui 略人|和诱人|卖人]
  python .claude/skills/sync-sentencing/scripts/sync_lveren.py purge
  python .claude/skills/sync-sentencing/scripts/sync_lveren.py absorb
缺省三罪依次处理，任一罪 FAIL 则退出码 1。基准变更（改值/加行）后重跑 plan→apply→verify。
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
BDIR = "src/附录/3-罪刑表/7-贼盗律/292-拐卖人"
BTAB = "src/附录/4-量刑表"
CTAB = "src/附录/5-尊卑相犯"

# 三罪配置：zui=严名（B/C 罪行列）；base=基准文件；old_b/old_c=历史合称词形（已 purge
# ＝留档）；states=基准情节状态域；b_after/b_next=B 层插入锚；c_next=C 层插入锚
CRIMES = OrderedDict([
    ("略人", dict(
        base=os.path.join(BDIR, "1-略人.xml").replace(os.sep, "/"),
        old_b="略（卖）人", old_c="略（卖）",
        states=["既遂", "未遂", "致伤", "致死"],
        b_next="和诱人",
    )),
    ("和诱人", dict(
        base=os.path.join(BDIR, "2-和诱人.xml").replace(os.sep, "/"),
        old_b="和诱（卖）人", old_c="和诱（卖）",
        states=["既遂", "未遂"],
        b_next="卖人",
    )),
    # 3-卖人.xml＝单罪「卖人」基准（用户 2026-12-21 再强调罪名＝卖人；2026-12-22 手段
    # 归一 b3f36460：4-和同相卖人.xml 删除，和同相卖 36 行以（和同相卖）前缀并入，
    # 独立罪 除名——absorb 动作删其旧行/块）：情节列＝（略卖）/（和诱卖）/（和同相卖）
    # 消歧前缀＋目的（状态），前缀随行保留——C 情节列逐字镜像含前缀，B 情形列＝
    # 前缀＋客体（目的）（状态）；和同相卖 行状态词＝已售/未售、「皆」随基准
    ("卖人", dict(
        base=os.path.join(BDIR, "3-卖人.xml").replace(os.sep, "/"),
        old_b=None, old_c=None,
        states=["既遂", "未遂", "致伤", "致死", "已售", "未售"],
        b_after="和诱人",   # 族序按基准表文件序：插 和诱人 组之后（略人→和诱人→卖人）
        c_next="殴打",       # 无既有块时插 殴打 块前（族尾）；再兜底＝法条序
        b_next="殴打",
    )),
])
FAMILY_ORDER = [z for z in sorted(CRIMES, key=lambda z: os.path.basename(CRIMES[z]["base"]))]
# 族序＝基准表文件序（1-略人→2-和诱人→3-卖人；2026-12-21 用户裁「这4个罪本身的顺序
# 按照 基准表的顺序」，reorder 动作强制；2026-12-22 手段归一后＝三罪）
ALL_TOK = list(dict.fromkeys(
    list(CRIMES) + [t for c in CRIMES.values()
                    for t in (c.get("old_b"), c.get("old_c"), c.get("c_rename")) if t]))

BASE_HDR = ["客体", "情节", "法定刑", "法条"]
BASE_HDR_2COL = ["客体", "*", "情节", "法定刑", "法条"]  # 拆两列形（循谋杀三基准 2026-12-22 用户裁「客体需要拆两列分开」；第二列 *＝单主体、主体+动词+客体＝拆分链）
MUDIS = ["为奴婢", "为部曲", "为妻妾子孙"]
VICTIMS = ["凡人", "（父母卖）子", "（嫡母、继母、慈母、养父母卖）子", "孙", "子孙之妻", "弟妹", "兄弟之子孙", "外孙", "从父弟妹", "从父兄弟之子孙", "他人部曲", "缌麻亲之部曲", "小功亲之部曲", "大功亲之部曲", "期亲之部曲"]  # 客体序＝config 行序（凡人@19→子@40→孙@41→子孙之妻@42→弟妹@56→兄弟之子孙@59→外孙@64→从父弟妹@67→从父兄弟之子孙@68→部曲系@86-90）；六卑幼＝2026-12-22 逐客体补充（兄弟之子孙/从父兄弟之子孙＝合并形循 config 组成行）
MUDI_RANK = {m: i for i, m in enumerate(MUDIS)}
OBJ_RANK = {v: i for i, v in enumerate(VICTIMS)}
B_OBJ_FORM = {}  # 基准裸 部曲→凡人之部曲 旧映射已废（2026-12-22 用户裁 客体改名 他人部曲，B 直用基准词形）；其余原样
LADDER = ["笞一十", "笞二十", "笞三十", "笞四十", "笞五十",
          "杖六十", "杖七十", "杖八十", "杖九十", "杖一百",
          "徒一年", "徒一年半", "徒二年", "徒二年半", "徒三年",
          "流二千里", "流二千五百里", "流三千里", "绞", "斩"]
PEN_OK = set(LADDER)          # 刑名阶梯；和同相卖人 基准带律文「皆」前缀（2026-12-21 用户裁「皆是刑罚的一部分」），校验/B 文件映射均剥皆取纯刑名
FATIAO_OK = {"292", "292.1", "292.2", "292.3", "294"}
# 292＝略人＋卖人（略卖）行；292.1＝和诱人＋卖人（和诱卖）凡人行（2026-12-21 用户改定）；292.2＝卖人（和同相卖）凡人行；292.3＝诸罪 部曲系行；294＝卖人 子之妻（略卖）（和卖）行（2026-12-22 用户裁）
# 基准出现过的法条；新增须人工确认后登记

# C 落点（镜像文件）：基准客体 -> [(相对 CTAB 路径, 表 title), ...]（多文件＝合并客体同值复制）——三罪共用
CFILES = OrderedDict([
    ("凡人", [("1-凡人.xml", "对凡人的犯罪")]),
    ("他人部曲", [("3-良贱/3-部曲（部曲妻、客女）/2-他人部曲（部曲妻、客女）/-.xml", "良人对他人部曲的犯罪")]),
    ("缌麻亲之部曲", [("3-良贱/3-部曲（部曲妻、客女）/2-他人部曲（部曲妻、客女）/1-缌麻亲之部曲（部曲妻、客女）.xml", "对缌麻亲之部曲的犯罪")]),
    ("小功亲之部曲", [("3-良贱/3-部曲（部曲妻、客女）/2-他人部曲（部曲妻、客女）/2-小功亲之部曲（部曲妻、客女）.xml", "对小功亲之部曲的犯罪")]),
    ("大功亲之部曲", [("3-良贱/3-部曲（部曲妻、客女）/2-他人部曲（部曲妻、客女）/3-大功亲之部曲（部曲妻、客女）.xml", "对大功亲之部曲的犯罪")]),
    ("期亲之部曲", [("3-良贱/3-部曲（部曲妻、客女）/2-他人部曲（部曲妻、客女）/4-期亲之部曲（部曲妻、客女）.xml", "对期亲之部曲的犯罪")]),
    # 子孙之妻＝2026-12-22 逐客体补充（合并形＝子之妻+孙之妻，config@42 用户裁）：主体视角既有表各复制同值
    # （循 殴打/过失杀伤 亲属 C 分主体文件惯例；C 行内容不含客体词，两文件行值相同）
    ("子孙之妻", [("2-亲属/7-姻亲/4-子之妻媵妾/1-子之妻.xml", "父母对子之妻的犯罪"),
                  ("2-亲属/7-姻亲/5-孙（曾孙、玄孙）之妻媵妾/1-孙（曾孙、玄孙）之妻.xml", "祖父母对孙（曾孙、玄孙）之妻的犯罪")]),
    # （主体卖）子 两链＝2026-12-22 逐客体补充：C 循 谋杀拆链「主体对完整名的犯罪」表路由——
    # 两表同在 2-子女/-.xml（父母对子女的犯罪／嫡母、继母、慈母、养父母对子女的犯罪）
    ("（父母卖）子", [("2-亲属/1-父母子女/2-子女/-.xml", "父母对子女的犯罪")]),
    ("（嫡母、继母、慈母、养父母卖）子", [("2-亲属/1-父母子女/2-子女/-.xml", "嫡母、继母、慈母、养父母对子女的犯罪")]),
    # 六卑幼＝2026-12-22 逐客体补充：主体视角既有表；兄弟之子孙/从父兄弟之子孙＝合并客体按 config
    # 组成摊入成分子表（循 子孙之妻 先例，C 行内容不含客体词故同值复制）
    ("孙", [("2-亲属/4-大功/2-大功卑幼/1-大功卑属/1-孙（女）、曾孙（女）、玄孙（女）/-.xml",
             "祖父母对孙（女）、曾祖父母对曾孙（女）、高祖父母对玄孙（女）的犯罪")]),
    ("弟妹", [("2-亲属/3-期亲/2-期亲卑幼/2-期亲弟妹/1-弟妹.xml", "尊长对弟妹的犯罪")]),
    ("兄弟之子孙", [("2-亲属/3-期亲/2-期亲卑幼/1-期亲卑属/1-兄弟之子（女）/-.xml", "尊长对兄弟之子女的犯罪"),
                    ("2-亲属/5-小功/2-小功卑幼/1-兄弟之孙（女）.xml", "尊长对兄弟之孙（女）的犯罪")]),
    ("外孙", [("2-亲属/6-缌麻/2-缌麻卑幼/1-外孙（女）.xml", "外祖父母对外孙（女）的犯罪")]),
    ("从父弟妹", [("2-亲属/4-大功/2-大功卑幼/2-大功弟妹/1-从父弟妹.xml", "尊长对从父弟妹的犯罪")]),
    ("从父兄弟之子孙", [("2-亲属/5-小功/2-小功卑幼/2-从父兄弟之子（女）.xml", "尊长对从父兄弟之子女的犯罪"),
                        ("2-亲属/6-缌麻/2-缌麻卑幼/2-从父兄弟之孙（女）.xml", "尊长对从父兄弟之孙（女）的犯罪")]),
])
CFILES = OrderedDict((k, [(os.path.join(CTAB, rel).replace(os.sep, "/"), t) for rel, t in locs]) for k, locs in CFILES.items())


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


def col0(line):
    c = cells(line)
    return c[0] if c else None


def crime_tok(line):
    c = col0(line)
    return c if c in ALL_TOK else None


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
def baseline(zui, cfg):
    L = read(cfg["base"])
    a0 = [i for i, l in enumerate(L) if l.startswith("<x-table")]
    b0 = [i for i, l in enumerate(L) if l.startswith("</x-table")]
    assert len(a0) == len(b0) == 1, "基准应为单表，现 %d 表: " % len(a0) + cfg["base"]
    a, b = a0[0], b0[0]
    t = table_title(L[a])
    assert t in ("", zui), "基准表 title 应缺省或为「%s」: %r" % (zui, t)
    hdr = cells(L[a + 1])
    assert hdr in (BASE_HDR, BASE_HDR_2COL), "基准表头应为 客体|情节|法定刑|法条 或拆两列 客体|*|情节|法定刑|法条: %r" % hdr
    two_col = hdr == BASE_HDR_2COL
    states_re = "|".join(cfg["states"])
    rows = []
    for l in L[a + 2:b]:
        c = cells(l)
        if not c:
            continue
        if two_col:
            assert len(c) == 5, "基准行列数异常: " + l
            if c[1] == "*":
                k = c[0]
            else:  # 拆分链行：键重构＝（主体卖）客体（下游 VICTIMS/CFILES/B 情形沿用括号链名）
                assert c[1].endswith(c[0]), "拆两列第二列词形异常（应 主体+动词+客体）: " + l
                k = "（%s）%s" % (c[1][:-len(c[0])], c[0])
            c = [k, c[2], c[3], c[4]]
        else:
            assert len(c) == 4, "基准行列数异常: " + l
        mm = re.fullmatch("(（[^（）]+）)?(%s)(?:（(%s)）)?" % ("|".join(MUDIS), states_re), c[1])
        assert mm, "情节词形异常（应 （罪前缀）目的（（状态）可选——2026-12-22 用户裁逐客体补充行无既遂/未遂之分＝无状态后缀））: " + c[1]
        assert c[0] in OBJ_RANK, "未知客体: " + c[0]
        bare_x = c[2][1:] if c[2].startswith("皆") else c[2]  # 「皆」＝刑罚组成部分（和同相卖人），校验/映射剥皆取纯刑名
        assert bare_x in PEN_OK, "法定刑词外: " + c[2]
        assert c[3] in FATIAO_OK, "法条词外（须人工登记 FATIAO_OK）: " + c[3]
        rows.append([c[0], mm.group(2), mm.group(3) or "", c[2], c[3], c[1]])  # r[2]＝状态（空串＝无状态档 2026-12-22）；r[5]＝情节原文（含罪前缀，C 逐字镜像用）
    assert rows, "基准无数据行: " + cfg["base"]
    assert len(set((r[0], r[5]) for r in rows)) == len(rows), "基准 (客体,情节原文) 有重复"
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
def b_expected(zui, rows):
    """刑罚名 -> 期望 B 行（4 格）。2026-12-21 用户裁：刑罚表/尊卑表 必须以基准表
    逐行一致（不多不少、每行逐字一致，仅允许括号方式不同）——情形词形一律
    客体（目的）（状态）全状态显式（既遂/已售 亦不省略），目的不脱、同值不并档，
    与基准行 1:1；裸 部曲→凡人之部曲；组内序＝客体rank→基准行现序〔2026-12-21
    用户裁「先客体顺序 后基准表顺序」；原 目的→状态→客体 历史组序作废〕。
    「皆」不入 B 值列（刑罚文件＝刑名本身），按剥皆刑名映射文件。"""
    groups = OrderedDict()
    for idx, (k, mudi, state, xing, fatiao, raw) in enumerate(rows):
        bare = xing[1:] if xing.startswith("皆") else xing  # 「皆」不入 B 值列（刑罚文件＝刑名本身），按剥皆刑名映射文件
        obj = B_OBJ_FORM.get(k, k)
        pre_m = re.match(r"^（[^（）]+）", raw)  # 罪前缀（卖人基准（略卖）/（和诱卖）/（和同相卖）/（和卖）），随行保留置首
        st = "（%s）" % state if state else ""  # 无状态档（2026-12-22 用户裁，如 子之妻）不带状态后缀
        shie = (pre_m.group(0) if pre_m else "") + "%s（%s）%s" % (obj, mudi, st)
        key = (OBJ_RANK[k], idx)
        groups.setdefault(bare, []).append((key, [zui, shie, "-", fatiao]))
    out = OrderedDict()
    for xing in sorted(groups, key=lambda x: LADDER.index(x)):
        out[xing] = [v for _, v in sorted(groups[xing], key=lambda t: t[0])]
    return out


def c_expected(zui, rows, shie_col):
    """客体 -> 期望 C 行（逐行镜像基准；情节列＝原文含罪前缀；列数随表头）。"""
    byk = OrderedDict()
    for k, mudi, state, xing, fatiao, raw in rows:
        byk.setdefault(k, []).append([zui, raw, xing] + shie_col + [fatiao])
    return byk


# ---------- B 计划 ----------
def b_plan(zui, cfg, rows):
    bfiles = discover_bfiles()
    exp = b_expected(zui, rows)
    plan, skips = OrderedDict(), []
    for name, tgt in exp.items():
        p = bfiles.get(name)
        if p is None:
            skips.append("B 无刑罚文件「%s」，%d 行 SKIP" % (name, len(tgt)))
            continue
        L = read(p)
        ob = cfg.get("old_b")
        old_idx = [i for i, l in enumerate(L) if ob and col0(l) == ob]
        idx = [i for i, l in enumerate(L) if col0(l) == zui]
        if idx:
            assert idx == list(range(idx[0], idx[0] + len(idx))), zui + " 行不连续 " + p
            old = [L[i] for i in idx]
            cur = [cells(o) for o in old]
            if cur == tgt:
                new = list(old)  # 值面全同：原行字节保留（幂等）
            elif len(old) == len(tgt):
                new = [substitute(o, v) for o, v in zip(old, tgt)]  # 同行数：槽位替换
            else:
                new = [old[j] if j < len(old) and cells(old[j]) == tgt[j] else TAB.join(tgt[j])
                       for j in range(len(tgt))]  # 行数变：逐位复用值同旧行
            plan.setdefault(p, []).append({"zui": zui, "pen": name, "kind": "repair", "idx": idx, "new": new, "n": len(tgt)})
        elif old_idx:
            assert old_idx == list(range(old_idx[0], old_idx[0] + len(old_idx))), cfg["old_b"] + " 行不连续 " + p
            pos = old_idx[-1] + 1
            ins = [TAB.join(v) for v in tgt]
            block = [""] + ins if pos < len(L) and not cells(L[pos]) else [""] + ins + [""]
            plan.setdefault(p, []).append({"zui": zui, "pen": name, "kind": "insert", "pos": pos, "block": block, "n": len(tgt)})
        else:
            ba = cfg.get("b_after")
            gi = [i for i, l in enumerate(L) if ba and col0(l) == ba]
            if gi:  # 插 b_after 罪组之后（略卖→略人 后、和诱卖→和诱人 后）
                pos = gi[-1] + 1
                ins = [TAB.join(v) for v in tgt]
                block = [""] + ins if pos < len(L) and not cells(L[pos]) else [""] + ins + [""]
                plan.setdefault(p, []).append({"zui": zui, "pen": name, "kind": "insert", "pos": pos, "block": block, "n": len(tgt)})
            else:
                bn = cfg.get("b_next")
                nxt = [i for i, l in enumerate(L) if bn and col0(l) == bn]
                if nxt:
                    ins = [TAB.join(v) for v in tgt] + [""]
                    plan.setdefault(p, []).append({"zui": zui, "pen": name, "kind": "insert", "pos": nxt[0], "block": ins, "n": len(tgt)})
                else:
                    skips.append("B %s 无 %s/%s/%s 组，%d 行 SKIP（插入位置需人工定）" % (p, cfg.get("old_b"), cfg.get("b_after"), cfg.get("b_next"), len(tgt)))
    return plan, skips


# ---------- C 计划 ----------
def c_plan(zui, cfg, rows):
    plan, skips = OrderedDict(), []
    for k, locs in CFILES.items():
        for p, title in locs:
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
            tgt = c_expected(zui, rows, shie_col).get(k, [])
            if not tgt:
                skips.append("C %s 基准无客体 %s，SKIP" % (p, k))
                continue
            body_rows = [L[i] for i in range(a + 2, b) if cells(L[i])]
            target = col_targets(body_rows, len(tgt[0]))
            rn = cfg.get("c_rename")
            idx = [i for i in range(a + 2, b)
                   if col0(L[i]) == zui or (rn and col0(L[i]) == rn)]
            oc = cfg.get("old_c")
            old_idx = [i for i in range(a + 2, b) if oc and col0(L[i]) == oc]
            if idx:
                assert idx == list(range(idx[0], idx[0] + len(idx))), zui + " 行不连续 " + p
                old = [L[i] for i in idx]
                cur = [cells(o) for o in old]
                if cur == tgt:
                    new = list(old)
                elif len(old) == len(tgt):
                    new = [substitute(o, v) for o, v in zip(old, tgt)]
                else:
                    new = [old[j] if j < len(old) and cells(old[j]) == tgt[j] else flow_mkline(tgt[j], target)
                           for j in range(len(tgt))]
                plan.setdefault(p, []).append({"zui": zui, "k": k, "title": title, "kind": "repair", "idx": idx, "new": new, "n": len(tgt)})
            elif old_idx:
                assert old_idx == list(range(old_idx[0], old_idx[0] + len(old_idx))), (oc or "?") + " 行不连续 " + p
                pos = old_idx[-1] + 1
                ins = [flow_mkline(v, target) for v in tgt]
                block = [""] + ins if pos < len(L) and not cells(L[pos]) else [""] + ins + [""]
                plan.setdefault(p, []).append({"zui": zui, "k": k, "title": title, "kind": "insert", "pos": pos, "block": block, "n": len(tgt)})
            else:
                ins = [flow_mkline(v, target) for v in tgt]
                cn = cfg.get("c_next")
                nx = [i for i in range(a + 2, b) if cn and col0(L[i]) == cn]
                if nx:  # 插 c_next 罪块之前（卖人→殴打 前；C 行内容不含客体词，合并客体各文件同值）
                    plan.setdefault(p, []).append({"zui": zui, "k": k, "title": title, "kind": "insert", "pos": nx[0], "block": ins + [""], "n": len(tgt)})
                    continue
                # 按法条序插第一个更大法条罪组之前；组末则追加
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
                if nxt is not None:
                    plan.setdefault(p, []).append({"zui": zui, "k": k, "title": title, "kind": "insert", "pos": nxt, "block": ins + [""], "n": len(tgt)})
                else:
                    plan.setdefault(p, []).append({"zui": zui, "k": k, "title": title, "kind": "insert", "pos": b, "block": [""] + ins, "n": len(tgt)})
    return plan, skips


def peek(p):
    """宽容读取（供全树扫描）：容忍 BOM 与混合换行。"""
    b = open(full(p), "rb").read()
    return b.decode("utf-8-sig").replace(CRLF, "\n").split("\n")


def leftovers(selected, plans):
    """全树扫描：所选罪的 token（严名＋合称名）出现在计划文件之外 → 报告。"""
    known = set()
    for bp, cp in plans.values():
        known |= set(bp) | set(cp)
    out = []
    for zui in selected:
        cfg = CRIMES[zui]
        toks = {t for t in (zui, cfg.get("old_b"), cfg.get("old_c"), cfg.get("c_rename")) if t}
        for root, tag in ((BTAB, "B"), (CTAB, "C")):
            for dirpath, _d, files in os.walk(os.path.join(ROOT, root)):
                for fn in files:
                    if not fn.endswith(".xml"):
                        continue
                    p = os.path.relpath(os.path.join(dirpath, fn), ROOT).replace(os.sep, "/")
                    if p in known:
                        continue
                    if any(col0(l) in toks for l in peek(p)):
                        out.append("%s[%s] %s" % (tag, zui, p))
    return out


# ---------- 三个动作 ----------
def run_crimes(sel):
    zuis = [z for z in CRIMES if not sel or z in sel]
    assert zuis, "无所选罪: %r" % (sel,)
    data = OrderedDict()
    for zui in zuis:
        cfg = CRIMES[zui]
        rows = baseline(zui, cfg)
        bp, bs = b_plan(zui, cfg, rows)
        cp, cs = c_plan(zui, cfg, rows)
        data[zui] = {"cfg": cfg, "rows": rows, "bp": bp, "cp": cp, "skips": bs + cs}
    return data


def block_pos(bl):
    return bl["idx"][0] if bl["kind"] == "repair" else bl["pos"]


def plan(sel):
    data = run_crimes(sel)
    for zui, d in data.items():
        cfg = d["cfg"]
        ob, oc, rn = cfg.get("old_b"), cfg.get("old_c"), cfg.get("c_rename")
        note = "%s/%s 零触碰" % (ob, oc) if ob else ("无合称词形；C 旧形「%s」就地改名" % rn if rn else "无合称词形")
        print("══ 罪「%s」 基准 %s 单表：%d 行 / %d 客体（罪行严格写作「%s」；%s）" %
              (zui, cfg["base"], len(d["rows"]), len(set(r[0] for r in d["rows"])), zui, note))
        for s in d["skips"]:
            print("SKIP", s)
        for p, blocks in d["bp"].items():
            L = read(p)
            for bl in blocks:
                if bl["kind"] == "repair":
                    cur = [L[i] for i in bl["idx"]]
                    same = cur == bl["new"]
                    print("== B [%s] %s：%s" % (bl["pen"], p, "已一致" if same else "%d→%d 行" % (len(cur), len(bl["new"]))))
                    if not same:
                        for l in cur:
                            print("  -", show(l))
                        for l in bl["new"]:
                            print("  +", show(l))
                else:
                    print("== B [%s] %s：插入 %d 行 @ 行%d（%s 之后）" %
                          (bl["pen"], p, len(bl["block"]), bl["pos"] + 1, show(L[bl["pos"] - 1]) if bl["pos"] else "表首"))
                    for l in bl["block"]:
                        print("  +", show(l))
        for p, blocks in d["cp"].items():
            L = read(p)
            for bl in blocks:
                if bl["kind"] == "repair":
                    cur = [L[i] for i in bl["idx"]]
                    same = cur == bl["new"]
                    print("== C %s「%s」：%s" % (p, bl["title"], "已一致" if same else "%d→%d 行" % (len(cur), len(bl["new"]))))
                    if not same:
                        for l in cur:
                            print("  -", show(l))
                        for l in bl["new"]:
                            print("  +", show(l))
                else:
                    print("== C %s「%s」：插入 %d 行 @ 行%d（%s 之后）" %
                          (p, bl["title"], len(bl["block"]), bl["pos"] + 1, show(L[bl["pos"] - 1])))
                    for l in bl["block"]:
                        print("  +", show(l))
    lb = leftovers(list(data), {z: (d["bp"], d["cp"]) for z, d in data.items()})
    if lb:
        print("存在未纳入目标的罪组行:")
        for x in lb:
            print("  ?", x)


def apply(sel):
    data = run_crimes(sel)
    for zui, d in data.items():
        if git_status(d["cfg"]["base"]):
            print("注意：基准[%s]有未提交改动，按工作区现态同步" % zui)
        for s in d["skips"]:
            print("SKIP", s)
    allfiles = sorted(set(sum([list(d["bp"]) + list(d["cp"]) for d in data.values()], [])))
    for p in allfiles:
        assert git_status(p) == b"", "目标文件有未提交改动，先提交或还原: " + p
    byfile = OrderedDict()
    for zui, d in data.items():
        for p in set(d["bp"]) | set(d["cp"]):
            byfile.setdefault(p, []).extend(d["bp"].get(p, []) + d["cp"].get(p, []))
    for p, blocks in byfile.items():
        L = read(p)
        for bl in sorted(blocks, key=block_pos, reverse=True):
            if bl["kind"] == "repair":
                idx, new = bl["idx"], bl["new"]
                cur = [L[i] for i in idx]
                if cur == new:
                    print("无改动[%s] %s" % (bl["zui"], p))
                    continue
                L = L[:idx[0]] + new + L[idx[-1] + 1:]
                print("%s[%s] %s %d→%d 行" % (layer_of(bl), bl["zui"], bl.get("pen", bl.get("title", "")), len(cur), len(new)), p)
            else:
                L = L[:bl["pos"]] + bl["block"] + L[bl["pos"]:]
                print("%s[%s] 插入 %d 行 %s" % (layer_of(bl), bl["zui"], bl["n"], p))
        write(p, L)


def layer_of(bl):
    return "B" if "pen" in bl else "C"


def verify(sel):
    data = run_crimes(sel)
    nb = nc = 0
    for zui, d in data.items():
        cfg = d["cfg"]
        print("══ 罪「%s」" % zui)
        for s in d["skips"]:
            print("SKIP", s)
        for p, blocks in d["bp"].items():
            L, H = read(p), head(p)
            for bl in blocks:
                assert bl["kind"] == "repair", "B %s 应为修复态（先 apply）" % p
                cur = [L[i] for i in bl["idx"]]
                assert cur == bl["new"], "B 块落后于基准（先 apply）: " + p
                assert L[bl["idx"][0] - 1] == "" and L[bl["idx"][-1] + 1] == "", "%s 组空行分隔缺失 " % zui + p
                nb += len(cur)
            ob = cfg.get("old_b")
            if ob:
                gold_old = [l for l in H if col0(l) == ob]
                now_old = [l for l in L if col0(l) == ob]
                assert now_old == gold_old, "%s 行被改（应零触碰）: %s @ %s" % (ob, zui, p)
                note = "（%s %d 行零触碰）" % (ob, len(now_old))
            else:
                note = "（无合称词形）"
            keep = [l for l in L if not crime_tok(l) and col0(l) not in ABSORB_TOKS and cells(l)]
            keep_h = [l for l in H if not crime_tok(l) and col0(l) not in ABSORB_TOKS and cells(l)]
            assert keep == keep_h, "非目标行被改 " + p
            print("B OK", p, sum(bl["n"] for bl in blocks), "行" + note)
        for p, blocks in d["cp"].items():
            L, H = read(p), head(p)
            for bl in blocks:
                assert bl["kind"] == "repair", "C %s 应为修复态（先 apply）" % p
                cur = [L[i] for i in bl["idx"]]
                assert cur == bl["new"], "C 块落后于基准（先 apply）: " + p
                prev = L[bl["idx"][0] - 1]
                assert prev == "" or prev.startswith("罪行"), \
                    "%s 块前空行/表头缺失 " % zui + p  # 表首块可直接贴表头（部曲系单表既有惯例）
                j = bl["idx"][-1] + 1
                nxt = L[j] if j < len(L) else ""
                assert nxt == "" or nxt.startswith("</x-table"), \
                    "%s 块后空行/表尾缺失 " % zui + p  # 表尾块可直接贴 </x-table>（既有惯例）
                nc += len(cur)
            oc, rn = cfg.get("old_c"), cfg.get("c_rename")
            if oc:
                gold_old = [l for l in H if col0(l) == oc]
                now_old = [l for l in L if col0(l) == oc]
                assert now_old == gold_old, "%s 行被改（应零触碰）: %s @ %s" % (oc, zui, p)
                note = "（%s %d 行零触碰）" % (oc, len(now_old))
            else:
                note = "（无合称词形）"
            if rn:
                assert not [l for l in L if col0(l) == rn], \
                    "C 旧形「%s」未全部改名（应零残留）: %s" % (rn, p)
            keep = [l for l in L if not crime_tok(l) and col0(l) not in ABSORB_TOKS and cells(l)]
            keep_h = [l for l in H if not crime_tok(l) and col0(l) not in ABSORB_TOKS and cells(l)]
            assert keep == keep_h, "非目标行被改 " + p
            print("C OK", p, note,
                  "；".join("%s %d 行" % (bl["title"], bl["n"]) for bl in blocks))
    lb = leftovers(list(data), {z: (d["bp"], d["cp"]) for z, d in data.items()})
    assert not lb, "存在未纳入目标的罪组行: %r" % lb
    bad = []
    for root in (BTAB, CTAB):
        for dirpath, _d, files in os.walk(os.path.join(ROOT, root)):
            for fn in files:
                if fn.endswith(".xml"):
                    p = os.path.relpath(os.path.join(dirpath, fn), ROOT).replace(os.sep, "/")
                    L = peek(p)
                    if not any(l.startswith("<x-table") for l in L):
                        continue  # 无 x-table 文件（如 6-上请.xml）跳过
                    for a0, b0 in table_spans(L, p):  # 逐表断言（一文件多主体表各含族块，2026-12-22 卖子两链先例）
                        seq = [r[0] for r in _family_runs(L[a0:b0 + 1])]
                        if seq and seq != [z for z in FAMILY_ORDER if z in seq]:
                            bad.append("%s@%d: %s" % (p, a0, " ".join(seq)))
    assert not bad, "292 族组序偏离基准表序: %r" % bad
    n_rows = sum(len(d["rows"]) for d in data.values())
    nbf = len(set(sum([list(d["bp"]) for d in data.values()], [])))
    ncf = len(set(sum([list(d["cp"]) for d in data.values()], [])))
    print("VERIFY OK：基准合计 %d 行 ↔ B %d 行（%d 刑罚文件）↔ C %d 行（%d 客体文件）1:1；合称行与非目标行均==HEAD" %
          (n_rows, nb, nbf, nc, ncf))


# ---------- 行删除动作（整块删除＋清一侧相邻空行，断言全树零残留） ----------
COMPOUND_B = ["略（卖）人", "和诱（卖）人"]  # 历史合称词形＝略人＋略卖人／和诱人＋和诱卖人（2026-12-21 用户令 purge，已清＝留档）
COMPOUND_C = ["略（卖）", "和诱（卖）"]
# 吸收式废止（2026-12-22 用户令「将和同相卖作为与略卖、和诱卖同位阶的手段并入卖人」）：
# 独立罪「和同相卖人」旧行/块，被 卖人（和同相卖）前缀行取代（C 侧 36 行系 2026-12-21
# c_rename 后的 和同相卖人 形；B 侧 36 行散布 9 刑罚文件）
ABSORB_B = ["和同相卖人"]
ABSORB_C = ["和同相卖人"]
ABSORB_TOKS = set(ABSORB_B) | set(ABSORB_C)


def del_blocks(L, idxs):
    """删除 idxs 各连续块（整块行＋其一侧相邻空行，保组间单空行分隔）。"""
    runs, cur = [], []
    for i in idxs:
        if cur and i != cur[-1] + 1:
            runs.append(cur)
            cur = []
        cur.append(i)
    if cur:
        runs.append(cur)
    out = list(L)
    for run in sorted(runs, key=lambda r: r[0], reverse=True):
        a0, n = run[0], len(run)
        if a0 + n < len(out) and out[a0 + n] == "":
            del out[a0:a0 + n + 1]      # 块后空行随删
        elif a0 > 0 and out[a0 - 1] == "":
            del out[a0 - 1:a0 + n]      # 块前空行随删
        else:
            del out[a0:a0 + n]          # 表首/表尾贴边，无空行可清
    return out


def scan_tokens(toks):
    """B/C 全树扫描含 token 行的文件 -> [(路径, 行号列表)]。"""
    out = []
    for root in (BTAB, CTAB):
        for dirpath, _d, files in os.walk(os.path.join(ROOT, root)):
            for fn in files:
                if not fn.endswith(".xml"):
                    continue
                p = os.path.relpath(os.path.join(dirpath, fn), ROOT).replace(os.sep, "/")
                idx = [i for i, l in enumerate(peek(p)) if col0(l) in toks]
                if idx:
                    out.append((p, idx))
    return out


def purge_tokens(toks, label):
    hits = scan_tokens(toks)
    if not hits:
        print("无可删行（已清：%s）" % label)
        return
    for p, _ in hits:
        assert git_status(p) == b"", "目标文件有未提交改动，先提交或还原: " + p
    nfile = nrow = 0
    for p, _ in hits:
        L = read(p)
        idx = [i for i, l in enumerate(L) if col0(l) in toks]
        L2 = del_blocks(L, idx)
        write(p, L2)
        nfile += 1
        nrow += len(idx)
        print("PURGE", p, len(idx), "行")
    rest = scan_tokens(toks)
    assert not rest, "删后仍残留: %r" % rest
    print("PURGE DONE：%d 文件、%d 行删除（%s）；全树零残留" % (nfile, nrow, label))


def purge():
    purge_tokens(set(COMPOUND_B) | set(COMPOUND_C),
                 "历史合称行 略（卖）人/和诱（卖）人/略（卖）/和诱（卖）")


def absorb():
    purge_tokens(ABSORB_TOKS, "独立罪 和同相卖人 旧行/块（已被 卖人（和同相卖）行取代）")


# ---------- 族间序（2026-12-21 用户裁：各罪本身的顺序按照基准表文件序） ----------
def _family_runs(L):
    """行列表内 292 族罪块（连续行段）-> [[罪, [行号...]], ...]（按出现序）。"""
    runs = []
    for i, l in enumerate(L):
        c = cells(l)
        if c and c[0] in FAMILY_ORDER:
            if runs and runs[-1][0] == c[0] and runs[-1][1][-1] == i - 1:
                runs[-1][1].append(i)
            else:
                runs.append([c[0], [i]])
    return runs


def reorder():
    toks = set(FAMILY_ORDER)
    hits = []
    for root in (BTAB, CTAB):
        for dirpath, _d, files in os.walk(os.path.join(ROOT, root)):
            for fn in files:
                if fn.endswith(".xml"):
                    p = os.path.relpath(os.path.join(dirpath, fn), ROOT).replace(os.sep, "/")
                    runs = _family_runs(peek(p))
                    if len(runs) >= 2:
                        hits.append((p, [r[0] for r in runs]))
    n = 0
    for p, seq in hits:
        want = [z for z in FAMILY_ORDER if z in seq]
        if seq == want:
            continue
        assert git_status(p) == b"", "目标文件有未提交改动: " + p
        L = read(p)
        runs = _family_runs(L)
        s, e = runs[0][1][0], runs[-1][1][-1]
        for i in range(s, e + 1):
            c = cells(L[i])
            assert not c or c[0] in toks, "跨组间隔非空行，需人工: %s :: %s" % (p, show(L[i]))
        blocks = OrderedDict()
        for g, idxs in runs:
            blocks.setdefault(g, []).extend(L[i] for i in idxs if s <= i <= e)
        ns = []
        for z in want:
            if ns:
                ns.append("")
            ns.extend(blocks[z])
        L = L[:s] + ns + L[e + 1:]
        write(p, L)
        n += 1
        print("REORDER", p, " ".join(seq), "→", " ".join(want))
    print("REORDER DONE：%d 文件重排（族序＝%s，按基准表文件序）" % (n, "→".join(FAMILY_ORDER)))


def main():
    argv = sys.argv[1:]
    cmd = argv[0] if argv else ""
    sel = None
    if "--zui" in argv:
        i = argv.index("--zui")
        assert i + 1 < len(argv), "--zui 需要罪名参数（略人|和诱人|卖人）"
        sel = [argv[i + 1]]
        assert sel[0] in CRIMES, "--zui 未登记罪: " + sel[0]
    if cmd == "plan":
        plan(sel)
    elif cmd == "apply":
        apply(sel)
    elif cmd == "verify":
        verify(sel)
    elif cmd == "purge":
        purge()
    elif cmd == "absorb":
        absorb()
    elif cmd == "reorder":
        reorder()
    else:
        print(__doc__)
        raise SystemExit(2)


if __name__ == "__main__":
    try:
        main()
    except AssertionError as e:
        print("FAIL:", e)
        raise SystemExit(1)
