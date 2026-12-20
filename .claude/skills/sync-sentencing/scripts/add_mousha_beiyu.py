#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
add_mousha_beiyu.py —— 谋杀卑幼新客体一键落地（可复用脚本）
（2026-12-20 用户令：后续新增谋杀卑幼客体仅执行本脚本，脚本出错才介入修复）

用法（仓库根执行）:
  python .claude/skills/sync-sentencing/scripts/add_mousha_beiyu.py <客体> [--dry]
  --dry 只推导与预览，不写盘、不提交、不跑同步。

多主体客体自动拆链（2026-12-20 用户裁「子 分为 （父母谋杀）子 和
（嫡母、继母、慈母、养父母谋杀）子」）：殴杀量刑表同客体多行时，逐锚点行拆链——
主体＝第二列去「殴＋客体」尾，链名＝（主体谋杀）客体；逐链串行落格（后链见前链
已落行：插入序 config 剥标记随基名取序、同位兄弟链接排其后；C 落点按主体路由到
「主体对完整名的犯罪」标题表；CFILES 登记为 {客体: 表题} 字典形，sync 两脚本
已支持按表路由）。单主体客体行为与旧版完全一致。

每客体自动完成（各步独立幂等，中断后重跑自动收敛）：
  1. 锚点：殴杀量刑表 该客体各行 → 拆链；取 非刃故杀/刃故杀（列值取「（故殴）」段
     或单值，去「皆」）；任一链刃差（两值不等）→ FAIL（256-谋杀「（用刃）」列形 与
     刃差谋杀量刑表形 待用户裁定，如 孙/子）。
  2. 谋杀量刑表（X）.xml 新建（src/释义/量刑表/谋杀/；拆分链文件名拼接形
     谋杀量刑表（父母谋杀子）.xml，循 殴打量刑表（父母殴子） 先例；主犯=谋杀三档；
     预谋/致伤：从犯（重要作用）=−1、（次要作用）同值不另减、（没有实施）=−2；
     致死：−1/−2/−3。UTF-8 无 BOM、CRLF、无尾换行，循兄弟之子模板）。
  3. 256-谋杀.xml 上表+1行、下表+预谋/致伤/致死 3行（预谋=故杀−2/致伤=−1/致死=故杀；
     十恶均不睦；法条 253.1）。
  4. 264.1-厌魅.xml / 264.2-诅咒.xml 上矩阵+1行（末列 ×）、下明细+6行
     （意图杀人=谋杀预谋−2、意图杀人致伤=谋杀致伤−2、意图致人疾苦=再−2、
     意图致人疾苦致伤=再−2、两致死档=谋杀死刑档不减等；十恶：厌魅 意图杀人三档
     不道\\n不睦、诅咒 不睦、疾苦一律 -；法条 264）。
  5. 插入位＝config/客体优先级.txt 序（精确匹配→组合匹配〔客体名按 、 拆分各部分精确
     命中取最前位，含 = 合并类合成名；2026-12-20 改，不再前缀匹配〕；拆分链剥
     （主体谋杀）标记随基名取序；未收录 FAIL）。
  6. C 侧 5-尊卑相犯 落 目录 -.xml（基名映射见 CMAP，未收录 FAIL）：
     播种 谋杀N行（无刃差 3/刃差 6）＋厌魅6行＋诅咒6行——拆分链按主体路由到「主体对完整名的犯罪」
     标题表（循 子女-.xml 既有双主体表结构；表缺失/4 列旧形 → FAIL 人工定位）；
     非拆分链落首表（5 列头表插于首个后继罪行块（殴打等）前；4 列旧形→文件首表前
     插独立 x-table（自带 5 列头，循 92ebacc 形））。
  7. B 侧 4-量刑表 刑罚文件无同族罪块时播种（谋杀锚 厌魅块前、厌魅锚 诅咒块前、
     诅咒锚 厌魅块后；无锚可依 → FAIL 人工定位，落过一次后由同步脚本接管）。
  8. CFILES 登记（sync_mousha.py/sync_yanmei.py）：非拆分链 列表形；拆分链
     字典形 {客体: 表题}（同文件续链并入既有字典；同文件已有列表形登记则 FAIL）。
  9. 分笔提交（基准+量刑表 / 种子+CFILES 登记 / 同步落盘，只 add 本次涉及路径），
     然后依次跑 sync_mousha plan→apply→verify 与 sync_yanmei plan→apply→verify
     （任一 FAIL 即止，按输出修复本脚本后重跑即可收敛）。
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
TW = 4

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
OU_SHA = "src/释义/量刑表/殴打/殴杀量刑表.xml"
MOUSHA = "src/附录/3-罪刑表/7-贼盗律/256-谋杀.xml"
YANMEI = "src/附录/3-罪刑表/7-贼盗律/264.1-厌魅.xml"
ZUZHOU = "src/附录/3-罪刑表/7-贼盗律/264.2-诅咒.xml"
LX_DIR = "src/释义/量刑表/谋杀"
CONFIG = ".claude/skills/sync-sentencing/config/客体优先级.txt"
SYNC_DIR = ".claude/skills/sync-sentencing/scripts"
BTAB = "src/附录/4-量刑表"
CTAB = "src/附录/5-尊卑相犯"

LADDER = ["笞一十", "笞二十", "笞三十", "笞四十", "笞五十",
          "杖六十", "杖七十", "杖八十", "杖九十", "杖一百",
          "徒一年", "徒一年半", "徒二年", "徒二年半", "徒三年",
          "流二千里", "流二千五百里", "流三千里", "绞", "斩"]
IDX = {v: i for i, v in enumerate(LADDER)}

HDR5 = ["客体", "情节", "法定刑", "十恶", "法条"]
HDR6 = ["客体", "*", "情节", "法定刑", "十恶", "法条"]
# 256-谋杀 拆两列新形（2026-12-20 用户裁）：第一列裸客体、第二列 主体谋杀子（单主体 *）
MOU_STAGES = ["预谋", "致伤", "致死"]
LATER_BLOCKS = {"殴打", "过失杀伤", "詈骂", "告言", "诬告", "诈称",
                "闻丧", "居丧", "供养有缺", "违犯教令"}
# B 无三罪块刑罚文件的整组锚候选（按法条序取首个在文件中出现的罪行块，三罪组置于其前——
# 循 2-徒二年半/1-杖一百 先例「置于 盗(270) 块前」＝本规则特例；全缺 → FAIL 人工定位）
B_GROUP_ANCHORS = ["盗", "略（卖）人", "和诱（卖）人", "和同相卖人", "殴打",
                   "过失杀伤", "詈骂", "告言", "诬告", "诈称"]

MARK_RE = re.compile(r"^（(.+)谋杀）(.+)$")


def split_of(ke):
    """（主体谋杀）客体 拆分链名 → (主体, 基名)；非拆分名 → None。"""
    m = MARK_RE.match(ke)
    return (m.group(1), m.group(2)) if m else None


# C 落点映射：基名 -> (5-尊卑相犯 相对路径, 完整类推名)。用户裁：落目录 -.xml、
# 未明确说明时男女同处理（子 表示 子女）。拆分链共用基名落点文件。未登记 → FAIL。
CMAP = OrderedDict([
    ("兄弟之子", ("2-亲属/3-期亲/2-期亲卑幼/1-期亲卑属/1-兄弟之子（女）/-.xml", "兄弟之子（女）")),
    ("弟妹", ("2-亲属/3-期亲/2-期亲卑幼/2-期亲弟妹/1-弟妹.xml", "弟妹")),
    ("孙", ("2-亲属/4-大功/2-大功卑幼/1-大功卑属/1-孙（女）、曾孙（女）、玄孙（女）/-.xml",
            "孙（女）、曾孙（女）、玄孙（女）")),
    ("从父弟妹", ("2-亲属/4-大功/2-大功卑幼/2-大功弟妹/1-从父弟妹.xml", "从父弟妹")),
    ("大功卑幼", ("2-亲属/4-大功/2-大功卑幼/-.xml", "大功卑幼")),
    ("兄弟之孙", ("2-亲属/5-小功/2-小功卑幼/1-兄弟之孙（女）.xml", "兄弟之孙（女）")),
    ("从父兄弟之子", ("2-亲属/5-小功/2-小功卑幼/2-从父兄弟之子（女）.xml", "从父兄弟之子（女）")),
    ("小功卑幼", ("2-亲属/5-小功/2-小功卑幼/-.xml", "小功卑幼")),
    ("外孙", ("2-亲属/6-缌麻/2-缌麻卑幼/1-外孙（女）.xml", "外孙（女）")),
    ("从父兄弟之孙", ("2-亲属/6-缌麻/2-缌麻卑幼/2-从父兄弟之孙（女）.xml", "从父兄弟之孙（女）")),
    ("缌麻卑幼", ("2-亲属/6-缌麻/2-缌麻卑幼/-.xml", "缌麻卑幼")),
    ("子", ("2-亲属/1-父母子女/2-子女/-.xml", "子女")),
])


def fail(msg):
    print("FAIL:", msg)
    raise SystemExit(1)


def show(line):
    return line.replace(TAB, "<T>").replace(SEP, "⏎")


def full(p):
    return os.path.join(ROOT, p)


def read(p):
    b = open(full(p), "rb").read()
    assert not b.startswith(bytes([239, 187, 191])), "BOM " + p
    assert b.count(b"\r\n") == b.count(b"\n") == b.count(b"\r"), "非纯 CRLF " + p
    return b.decode("utf-8").split(CRLF)


def write(p, lines):
    open(full(p), "wb").write(CRLF.join(lines).encode("utf-8"))


def cells(line):
    return [c.strip() for c in line.split(TAB) if c.strip()]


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


def col_targets(rows, n):
    t = []
    for c in range(n):
        col = Counter(starts(r)[c] for r in rows)
        best = max(col.values())
        t.append(min(v for v, k in col.items() if k == best))
    return t


def splice(L, ins):
    """ins: [(行号, [行...])]；按行号倒序插入，行号均基于原列表。"""
    for idx, rows in sorted(ins, key=lambda t: -t[0]):
        L = L[:idx] + rows + L[idx:]
    return L


def blocks(L):
    a0 = [i for i, l in enumerate(L) if l.startswith("<x-table")]
    b0 = [i for i, l in enumerate(L) if l.startswith("</x-table")]
    assert len(a0) == len(b0) and a0, "x-table 未闭合或缺失"
    return list(zip(a0, b0))


def table_title(line):
    m = re.search(r'title="([^"]*)"', line)
    return m.group(1) if m else ""


def pen(s):
    return s[1:] if s.startswith("皆") else s


def fold_q(q):
    """（用刃）X → 用刃X（已裁 ④ B 段复合折形去内层括，2026-12-20）；其余原样。"""
    m = re.fullmatch("（用刃）(.+)", q)
    return ("用刃" + m.group(1)) if m else q


def mou_stages_full(ch):
    """谋杀全档 (情节, 值)：无刃差 3 档；刃差 6 档逐档交排（已裁 ②，2026-12-20）。"""
    if ch["fw"] == ch["ry"]:
        return [("预谋", ch["yu_mou"]), ("致伤", ch["zhi_shang"]), ("致死", ch["zhi_si"])]
    return [("预谋", ch["yu_mou"]), ("（用刃）预谋", ch["yu_mou_y"]),
            ("致伤", ch["zhi_shang"]), ("（用刃）致伤", ch["zhi_shang_y"]),
            ("致死", ch["zhi_si"]), ("（用刃）致死", ch["zhi_si_y"])]


def lead_pair(ke):
    """罪刑表拆两列两前列（2026-12-20 用户裁）：拆分链 → (子, 父母谋杀子)；
    单主体 → (X, *)。"""
    m = split_of(ke)
    if m:
        return m[1], m[0] + "谋杀" + m[1]
    return ke, "*"


def step_down(v, n):
    assert v in IDX, "刑罚词不在二十等阶梯: " + v
    i = IDX[v] - n
    assert i >= 0, "减等越界: %s −%d" % (v, n)
    return LADDER[i]


def gu_sha(cell):
    """殴杀列值 → 故杀值（有（斗殴）/（故殴）拆段取（故殴）段，单值直取）。"""
    segs = [s.strip() for s in cell.split(SEP)]
    if len(segs) == 1:
        assert "（斗殴）" not in segs[0], "列值仅有（斗殴）段、无（故殴）可锚: " + cell
        return segs[0]
    for s in segs:
        if "（故殴）" in s:
            return s.replace("（故殴）", "").strip()
    fail("列值无（故殴）段可锚: " + cell)


def config_list():
    txt = open(full(CONFIG), encoding="utf-8").read()
    out = []
    for line in txt.splitlines():
        s = line.strip()
        if s == "--":
            break
        if not s or s.startswith("#"):
            continue
        out.append(s)
    return out


def config_rank_map(cl):
    """config 名称→序位：普通行取本名；= 合并类行取合成名（= 左侧）。
    2026-12-20 用户定：不再前缀匹配，以精确匹配为准、支持组合匹配。"""
    pos = {}
    for i, s in enumerate(cl):
        name = s.split("=", 1)[0].strip()
        assert name and name not in pos, "config 客体重名: " + name
        pos[name] = i
    return pos


def cindex(cl, k):
    """config 序位（2026-12-20 规则）：拆分链剥 （主体谋杀） 标记随基名取序；
    精确匹配（含 = 合并类合成名）；无精确 → 组合匹配：按 、 拆分，各部分均须
    精确命中，取各部分最前位。不再前缀匹配。"""
    m = split_of(k)
    if m:
        k = m[1]
    pos = config_rank_map(cl)
    if k in pos:
        return pos[k]
    parts = k.split("、")
    if len(parts) > 1 and all(p in pos for p in parts):
        return min(pos[p] for p in parts)
    fail("客体无法精确/组合匹配 config/客体优先级.txt（须用户裁决：补录 config 或示下落位后重跑）: " + k)


def insert_rel(rows, ke, cl, two_lead=False):
    """rows=某表数据行；返回新客体行应插入的相对行号（0=紧随表头）。
    one_lead（264 等旧形，组键=col0）：锚=config 序位在新客体之前、且序位最大；
    拆分链同位兄弟链（（主体谋杀）客体 词形）接排其后。无锚置顶。
    two_lead（256 拆两列新形，组键=(col0,col1)）：col0=裸客体取序；同基名的
    兄弟链组（col1≠*）视为前驱接排其后（父母谋杀子 → 嫡母谋杀子…）。
    同序位多组并列时取文件中最后一个组（孙 须整体排在 子 两链之后——2026-12-20
    用户纠：孙 曾被插到 子 两链中间，＝并列 tie 只取首组的缺陷）。"""
    groups = OrderedDict()
    for i, l in enumerate(rows):
        cs = cells(l)
        if not cs:
            continue
        key = (cs[0], cs[1] if len(cs) > 1 else "*") if two_lead else cs[0]
        g = groups.setdefault(key, [i, i])
        g[1] = i
    ki = cindex(cl, ke)
    best = None
    for k, (a, b) in groups.items():
        c0 = k[0] if two_lead else k
        ik = cindex(cl, c0)
        if two_lead:
            if ik > ki or (ik == ki and k[1] == "*"):
                continue
        else:
            if ik > ki or (ik == ki and split_of(k) is None):
                continue
        if best is None or ik >= best[0]:
            best = (ik, b)
    return (best[1] + 1) if best else 0


def bfile_map():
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


def b_anchor_at(L, zui):
    """B 播种锚位 → (at, pos, note)。同族锚优先（谋杀置厌魅块前/厌魅置诅咒块前/
    诅咒置厌魅块后）；厌魅无诅咒块时接谋杀块后；文件无任何同族块时整组置于
    B_GROUP_ANCHORS 首个在文件中出现的罪行块前（法条序，循 2-徒二年半/1-杖一百
    先例）；全缺 → (None, None, 人工定位提示）。dry 预检与实播种共用本函数。"""
    az, pos = {"谋杀": ("厌魅", "before"), "厌魅": ("诅咒", "before"),
               "诅咒": ("厌魅", "after")}[zui]
    idxs = [i for i, l in enumerate(L) if cells(l) and cells(l)[0] == az]
    if idxs:
        at = idxs[0] if pos == "before" else idxs[-1] + 1
        return at, pos, "锚 %s 块%s" % (az, "前" if pos == "before" else "后")
    if zui == "厌魅":
        m_idx = [i for i, l in enumerate(L) if cells(l) and cells(l)[0] == "谋杀"]
        if m_idx:
            return m_idx[-1] + 1, "after", "谋杀块后接排（文件无诅咒块）"
    for name0 in B_GROUP_ANCHORS:
        gid = [i for i, l in enumerate(L) if cells(l) and cells(l)[0] == name0]
        if gid:
            return gid[0], "before", "整组置于 %s 块前（文件无同族块）" % name0
    return None, None, "无同族块亦无整组锚"


def git_status(p):
    return subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--", p],
                          capture_output=True).stdout.decode("utf-8").strip()


def commit_if(msg, paths):
    dirty = [p for p in paths if git_status(p)]
    if not dirty:
        print("（无改动，跳过提交）", msg.split("：")[0])
        return
    subprocess.run(["git", "-C", ROOT, "add"] + dirty, check=True)
    r = subprocess.run(["git", "-C", ROOT, "commit", "-m", msg], capture_output=True, text=True)
    assert r.returncode == 0, "git commit 失败: " + (r.stderr or "")
    line = (r.stdout or "").splitlines()[0] if (r.stdout or "").splitlines() else "committed"
    print("提交", line, "→", len(dirty), "文件")


def run_sync(name, args):
    r = subprocess.run([sys.executable, os.path.join(ROOT, SYNC_DIR, name)] + args,
                       capture_output=True, text=True)
    out = (r.stdout or "") + (r.stderr or "")
    print(out, end="" if out.endswith("\n") else "\n")
    if r.returncode != 0:
        fail("%s %s 失败（退出码 %d），按上方输出修复本脚本后重跑（已落地部分幂等收敛）"
             % (name, " ".join(args), r.returncode))
    return out


# ---------- 拆链派生 ----------
def _derive_side(ch, sfx, gu):
    """谋杀三档单侧派生（sfx="" 非刃侧 / "_y" 用刃侧），逐级程序化验算。"""
    ch["zhi_si" + sfx] = gu
    ch["zhi_shang" + sfx] = step_down(gu, 1)
    ch["yu_mou" + sfx] = step_down(gu, 2)
    return ch


def derive_all(ke):
    """殴杀量刑表锚点 → 拆链清单。多主体行拆 （主体谋杀）客体 链（用户裁 2026-12-20）；
    减等逐链程序化验算。刃差链拆 非刃/（用刃）双侧派生；厌魅/诅咒 一律循非刃侧
    （用户既裁不区分用刃）。刃差表形裁齐前不放行（闸门清单见 fail 内，逐项收缩）。"""
    L = read(OU_SHA)
    bl = blocks(L)
    assert len(bl) == 1, "殴杀量刑表应单表"
    a, b = bl[0]
    rows = [cells(l) for l in L[a + 2:b] if cells(l)]
    hits = [r for r in rows if r[0] == ke]
    if not hits:
        fail("殴杀量刑表无该客体行（基准缺位，须用户提供）: " + ke)
    chains = []
    for r in hits:
        assert len(r) == 4, "殴杀量刑表行列数异常: " + str(r)
        if len(hits) == 1:
            name, subj = ke, None
        else:
            tail = "殴" + ke
            assert r[1].endswith(tail), "多主体行第二列词形异常（应为主体+殴+客体）: " + r[1]
            subj = r[1][:-len(tail)]
            assert subj, "主体为空: " + r[1]
            name = "（%s谋杀）%s" % (subj, ke)
        ch = {"ke": name, "subj": subj, "fw": pen(gu_sha(r[2])), "ry": pen(gu_sha(r[3]))}
        _derive_side(ch, "", ch["fw"])
        if ch["fw"] != ch["ry"]:
            _derive_side(ch, "_y", ch["ry"])
        else:
            ch.update(zhi_si_y=ch["zhi_si"], zhi_shang_y=ch["zhi_shang"], yu_mou_y=ch["yu_mou"])
        ch["k_sha"] = step_down(ch["yu_mou"], 2)        # 意图杀人 = 谋杀预谋 −2（非刃参照）
        ch["k_shang"] = step_down(ch["zhi_shang"], 2)   # 意图杀人致伤 = 谋杀致伤 −2
        ch["kb_sha"] = step_down(ch["k_sha"], 2)        # 意图致人疾苦 = 再 −2
        ch["kb_shang"] = step_down(ch["k_shang"], 2)    # 意图致人疾苦致伤 = 再 −2
        chains.append(ch)
    for ch in chains:
        tag = "锚点 %s［主体 %s］" % (ch["ke"], ch["subj"]) if ch["subj"] else "锚点 %s" % ke
        if ch["fw"] != ch["ry"]:
            print("%s：刃差——非刃故杀=%s，用刃故杀=%s（厌魅/诅咒 循非刃侧）" % (tag, ch["fw"], ch["ry"]))
            for name, v, vy in (("谋杀预谋", ch["yu_mou"], ch["yu_mou_y"]),
                                ("谋杀致伤", ch["zhi_shang"], ch["zhi_shang_y"]),
                                ("谋杀死刑", ch["zhi_si"], ch["zhi_si_y"]),
                                ("厌魅/诅咒 意图杀人", ch["k_sha"], None),
                                ("意图杀人致伤", ch["k_shang"], None),
                                ("意图杀人致死", ch["zhi_si"], None),
                                ("意图致人疾苦", ch["kb_sha"], None),
                                ("意图致人疾苦致伤", ch["kb_shang"], None),
                                ("意图致人疾苦致死", ch["zhi_si"], None)):
                if vy is None:
                    print("  %-18s %s" % (name, v))
                else:
                    print("  %-18s %s／（用刃）%s" % (name, v, vy))
        else:
            print("%s：非刃故杀=%s（用刃故杀=%s 同值，无刃差）" % (tag, ch["fw"], ch["ry"]))
            for name, v in (("谋杀预谋", ch["yu_mou"]), ("谋杀致伤", ch["zhi_shang"]), ("谋杀死刑", ch["zhi_si"]),
                            ("厌魅/诅咒 意图杀人", ch["k_sha"]), ("意图杀人致伤", ch["k_shang"]),
                            ("意图杀人致死", ch["zhi_si"]), ("意图致人疾苦", ch["kb_sha"]),
                            ("意图致人疾苦致伤", ch["kb_shang"]), ("意图致人疾苦致死", ch["zhi_si"])):
                print("  %-18s %s" % (name, v))
    return chains


def lx_path_of(base):
    """谋杀量刑表 文件路径：按基名一文件（二合一双表，用户裁 2026-12-20）。"""
    return "%s/谋杀量刑表（%s）.xml" % (LX_DIR, base)


LX_HEADER = "-\t主犯\t从犯\\n（重要作用）\t从犯\\n（次要作用）\t从犯\\n（没有实施）"


def lx_rows(ch):
    """单链表体行：无刃差 3 行；刃差 6 行逐档交排（已裁 ②③），从犯规则按档类
    照旧（预谋/致伤 −1/−1同值/−2；致死 −1/−2/−3），逐行独立适用。"""
    yu, shang, si = ch["yu_mou"], ch["zhi_shang"], ch["zhi_si"]
    rows = [("预谋", yu, False), ("致伤", shang, False), ("致死", si, True)]
    if ch["fw"] != ch["ry"]:
        rows = [("预谋", yu, False), ("（用刃）预谋", ch["yu_mou_y"], False),
                ("致伤", shang, False), ("（用刃）致伤", ch["zhi_shang_y"], False),
                ("致死", si, True), ("（用刃）致死", ch["zhi_si_y"], True)]
    out = []
    for q, v, deadly in rows:
        tail = (step_down(v, 1), step_down(v, 2), step_down(v, 3)) if deadly \
            else (step_down(v, 1), step_down(v, 1), step_down(v, 2))
        out.append("%s\t%s\t%s\t%s\t%s" % ((q, v) + tail))
    return out


def lx_file_lines(chains, base):
    """谋杀量刑表（base）.xml 行集：二合一双表——每链一表（拆分链 title=主体谋杀基名
    拼接形区分；单主体单表无 title，循模板旧形），表间空行、无尾换行。"""
    out = []
    for ch in chains:
        out.append('<x-table title="%s谋杀%s">' % (ch["subj"], base) if ch["subj"]
                   else "<x-table>")
        out.append(LX_HEADER)
        out.extend(lx_rows(ch))
        out.append("</x-table>")
        out.append("")
    return out[:-1]


def route_table(L, ch, c_full, c_path):
    """C 文件内该链落点表 (a, b)：拆分链按「主体对完整名的犯罪」标题精确定位
    （循 子女-.xml 既有双主体表结构）；非拆分链取首表（旧例）。"""
    spans = blocks(L)
    if not ch["subj"]:
        return spans[0]
    want = "%s对%s的犯罪" % (ch["subj"], c_full)
    hit = [ab for ab in spans if table_title(L[ab[0]]) == want]
    assert len(hit) == 1, "C 主体表「%s」未唯一定位（缺失或重复，须人工定位）: %s @ %s" % (want, c_full, c_path)
    return hit[0]


def run_chain(ch, base, c_rel, c_full, cl, dry):
    """单链落地管线（基准→量刑表→播种→登记→同步）；dry=True 只推导与预览。"""
    ke = ch["ke"]
    yu, shang, si = ch["yu_mou"], ch["zhi_shang"], ch["zhi_si"]
    yu_y, shang_y, si_y = ch["yu_mou_y"], ch["zhi_shang_y"], ch["zhi_si_y"]
    k_sha, k_shang, kb_sha, kb_shang = ch["k_sha"], ch["k_shang"], ch["kb_sha"], ch["kb_shang"]
    c_path = os.path.join(CTAB, c_rel)
    subj_tag = "（拆分链，主体 %s）" % ch["subj"] if ch["subj"] else ""

    # ---- 值行（无条件构造；new 用于写基准，播种复用） ----
    # 罪刑表拆两列两前列（2026-12-20 用户裁）：拆分链 (子, 父母谋杀子)；单主体 (X, *)
    lead = list(lead_pair(ke))
    # 上表格（已裁 ①）：无刃差单值；刃差 单格换行 非刃裸值\n刃值（用刃）
    def ucell(v, vy):
        return v if v == vy else SEP.join([v, vy + "（用刃）"])
    up_vals = lead + [ucell(yu, yu_y), ucell(shang, shang_y), ucell(si, si_y)]
    if ch["fw"] == ch["ry"]:
        dn_vals = [lead + [q, v, "不睦", "253.1"] for q, v in zip(MOU_STAGES, [yu, shang, si])]
    else:
        # 下表明细（已裁 ②）：刃差链逐档交排 预谋→（用刃）预谋→致伤→（用刃）致伤→致死→（用刃）致死
        dn_vals = []
        for q, v, vy in (("预谋", yu, yu_y), ("致伤", shang, shang_y), ("致死", si, si_y)):
            dn_vals.append(lead + [q, v, "不睦", "253.1"])
            dn_vals.append(lead + ["（用刃）" + q, vy, "不睦", "253.1"])
    mx_vals_ym = lead + [k_sha, k_shang, si, kb_sha, kb_shang, si, "×"]
    mx_vals_zz = list(mx_vals_ym)
    dt_vals_ym = [lead + ["意图杀人", k_sha, "不道\\n不睦", "264"],
                  lead + ["意图杀人致伤", k_shang, "不道\\n不睦", "264"],
                  lead + ["意图杀人致死", si, "不道\\n不睦", "264"],
                  lead + ["意图致人疾苦", kb_sha, "-", "264"],
                  lead + ["意图致人疾苦致伤", kb_shang, "-", "264"],
                  lead + ["意图致人疾苦致死", si, "-", "264"]]
    dt_vals_zz = [lead + ["意图杀人", k_sha, "不睦", "264"],
                  lead + ["意图杀人致伤", k_shang, "不睦", "264"],
                  lead + ["意图杀人致死", si, "不睦", "264"],
                  lead + ["意图致人疾苦", kb_sha, "-", "264"],
                  lead + ["意图致人疾苦致伤", kb_shang, "-", "264"],
                  lead + ["意图致人疾苦致死", si, "-", "264"]]

    # ---- 基准编辑计划 ----
    edits = []
    L = read(MOUSHA)
    bl = blocks(L)
    assert len(bl) == 2, "256-谋杀 应双表"
    (ua, ub), (da, db) = bl
    assert cells(L[ua + 1]) == ["客体", "*", "预谋", "致伤", "致死"], "谋杀上表表头异形（拆两列）"
    assert cells(L[da + 1]) == HDR6, "谋杀下表表头异形（拆两列）"
    up_rows = [l for l in L[ua + 2:ub] if cells(l)]
    dn_rows = [l for l in L[da + 2:db] if cells(l)]
    new_mode = all(cells(l)[0] != ke for l in dn_rows)
    if not new_mode:
        print("已落地（256-谋杀 下表已有 %s），进入收敛模式：仅补种子与同步" % ke)
    if new_mode:
        at_u = ua + 2 + insert_rel(up_rows, ke, cl, two_lead=True)
        at_d = da + 2 + insert_rel(dn_rows, ke, cl, two_lead=True)
        tg_u = col_targets(up_rows, 5)
        tg_d = col_targets(dn_rows, 6)
        edits.append((MOUSHA, [(at_u, [flow_mkline(up_vals, tg_u)]),
                               (at_d, [flow_mkline(v, tg_d) for v in dn_vals])]))
    for p in (YANMEI, ZUZHOU):
        L = read(p)
        bl = blocks(L)
        assert len(bl) == 2, p + " 应双表"
        (ma, mb), (ta, tb) = bl
        mh = cells(L[ma + 1])
        assert mh[0] == "客体" and len(mh) == 9 and mh[1] == "*" and mh[8] == "为求爱媚", p + " 矩阵表头异形（拆两列）"
        assert cells(L[ta + 1]) == HDR6, p + " 明细表头异形（拆两列）"
        mx_rows = [l for l in L[ma + 2:mb] if cells(l)]
        dt_rows = [l for l in L[ta + 2:tb] if cells(l)]
        if new_mode:
            at_m = ma + 2 + insert_rel(mx_rows, ke, cl, two_lead=True)
            at_t = ta + 2 + insert_rel(dt_rows, ke, cl, two_lead=True)
            vals = mx_vals_ym if p == YANMEI else mx_vals_zz
            dts = dt_vals_ym if p == YANMEI else dt_vals_zz
            edits.append((p, [(at_m, [flow_mkline(vals, col_targets(mx_rows, 9))]),
                              (at_t, [flow_mkline(v, col_targets(dt_rows, 6)) for v in dts])]))

    if dry:
        print("---- dry 预览（链 %s%s，不写盘不提交不同步） ----" % (ke, subj_tag))
        for p, ins in edits:
            print("[编辑]", p)
            for at, rws in ins:
                print("  @行%d" % at)
                for r in rws:
                    print("   +", show(r))
        Lc = read(c_path)
        ra, rb = route_table(Lc, ch, c_full, c_path)
        print("[C 播种]", c_path, "「%s」表（谋杀%d+厌魅6+诅咒6 行）" % (table_title(Lc[ra]), len(dn_vals)))
        print("[CFILES 登记] sync_mousha.py / sync_yanmei.py ←", c_rel)
        bm = bfile_map()
        seed_specs = []
        for zui, stages in (("谋杀", mou_stages_full(ch)),
                            ("厌魅", [("意图杀人", k_sha), ("意图杀人致伤", k_shang),
                                      ("意图杀人致死", si), ("意图致人疾苦", kb_sha),
                                      ("意图致人疾苦致伤", kb_shang), ("意图致人疾苦致死", si)]),
                            ("诅咒", [("意图杀人", k_sha), ("意图杀人致伤", k_shang),
                                      ("意图杀人致死", si), ("意图致人疾苦", kb_sha),
                                      ("意图致人疾苦致伤", kb_shang), ("意图致人疾苦致死", si)])):
            pens = OrderedDict()
            for q, v in stages:
                pens.setdefault(pen(v), []).append(q)
            for p_, qs in pens.items():
                seed_specs.append((zui, p_, qs))
        for zui, p_, qs in seed_specs:
            bp = bm.get(p_)
            L = read(bp)
            if any(cells(l) and cells(l)[0] == zui for l in L):
                continue
            at, pos, note = b_anchor_at(L, zui)
            print("[B 播种将执行] %s @ %s（%s%s）段=%s"
                  % (zui, bp, note, "→将FAIL" if at is None else "", "/".join(qs)))
        return

    # 1) 基准（谋杀量刑表已按基名一文件在 main 统一新建，不随链）
    c1_paths = []
    if new_mode:
        for p, ins in edits:
            write(p, splice(read(p), ins))
            c1_paths.append(p)
    commit_if("谋杀/厌魅/诅咒 基准补充客体 %s%s：锚点 殴杀量刑表 故杀 %s（用刃 %s，%s）；"
              "谋杀 预谋%s/致伤%s/致死%s（预谋−2/致伤−1/致死=故杀去皆，十恶均不睦，法条 253.1）；"
              "厌魅/诅咒 意图杀人%s/杀人致伤%s/杀人致死%s/疾苦%s/疾苦致伤%s/疾苦致死%s"
              "（意图杀人=谋杀−2、致伤=谋杀致伤−2、疾苦再−2、致死档不减等；为求爱媚 ×；"
              "意图杀人十恶 厌魅 不道\\n不睦/诅咒 不睦、疾苦 -）；插入位按 config/客体优先级；"
              "谋杀量刑表（基名）另笔统一新建（二合一双表，从犯规则按档类照旧）；docs/ 不代入"
              % (ke, subj_tag, si, ch["ry"],
                 "同值无刃差" if ch["fw"] == ch["ry"] else "刃差拆参照",
                 yu, shang, si,
                 k_sha, k_shang, si, kb_sha, kb_shang, si),
              c1_paths)

    # 2) C 播种 + CFILES 登记 + B 播种
    seed_paths = []
    L = read(c_path)
    a0, b0 = route_table(L, ch, c_full, c_path)
    if not any(cells(l) and cells(l)[0] == "谋杀" for l in L[a0 + 2:b0]):
        hdr = cells(L[a0 + 1])
        n = len(hdr)
        if n == 5:
            data = list(range(a0 + 2, b0))
            data_rows = [L[i] for i in data if cells(L[i])]
            later = [i for i in data if cells(L[i]) and cells(L[i])[0] in LATER_BLOCKS]
            assert later, "C 5列表无后继罪行块可定位: " + c_path
            tg = col_targets(data_rows, 5)
            c_dn = [["谋杀"] + v[2:] for v in dn_vals]   # C 行 col0=罪行；值行跳过拆两列两前列
            c_ym = [["厌魅"] + v[2:] for v in dt_vals_ym]
            c_zz = [["诅咒"] + v[2:] for v in dt_vals_zz]
            rows = ([flow_mkline(v, tg) for v in c_dn] + [""]
                    + [flow_mkline(v, tg) for v in c_ym] + [""]
                    + [flow_mkline(v, tg) for v in c_zz] + [""])
            write(c_path, splice(L, [(later[0], rows)]))
            seed_paths.append(c_path)
            print("C 播种（5列%s插于后继块前）"
                  % ("主体表「%s」" % table_title(L[a0]) if ch["subj"] else "首表"), c_path)
        elif n == 4 and not ch["subj"]:
            c_dn = [["谋杀"] + v[2:] for v in dn_vals]
            c_ym = [["厌魅"] + v[2:] for v in dt_vals_ym]
            c_zz = [["诅咒"] + v[2:] for v in dt_vals_zz]
            blk = (['<x-table title="尊长对%s的犯罪">' % c_full,
                    "罪行\t*\t法定刑\t十恶\t法条"]
                   + [TAB.join(v) for v in c_dn] + [""]
                   + [TAB.join(v) for v in c_ym] + [""]
                   + [TAB.join(v) for v in c_zz]
                   + ["</x-table>", ""])
            write(c_path, splice(L, [(a0, blk)]))
            seed_paths.append(c_path)
            print("C 播种（4列旧形→文件首表前独立块）", c_path)
        else:
            fail("C 表头 %d 列%s，形态不明（拆分链须 5 列主体表）: %s" % (n, subj_tag, c_path))
    else:
        print("C 已播种，跳过", c_path, "「%s」表" % table_title(L[a0]))

    for script in ("sync_mousha.py", "sync_yanmei.py"):
        sp = os.path.join(SYNC_DIR, script)
        t = open(full(sp), encoding="utf-8", newline="").read()
        m2 = re.search(r"CFILES = OrderedDict\(\[(.*?)\n\]\)", t, re.S)
        assert m2, "CFILES 块定位失败: " + script
        if ch["subj"]:
            title = "%s对%s的犯罪" % (ch["subj"], c_full)
            pair = '"%s": "%s"' % (ke, title)
            if pair in t:
                print("CFILES 已登记，跳过", script)
                continue
            m3 = re.search(r'\("%s", \{(.*?)\}\),' % re.escape(c_rel), t, re.S)
            if m3:  # 同文件既有字典形登记 → 并入
                t = t[:m3.end(1)] + ", " + pair + t[m3.end(1):]
                print("CFILES 并入字典", script, "→", c_rel)
            else:
                assert ('("%s", [' % c_rel) not in t, \
                    "同文件已按列表形登记，拆分链字典形登记冲突，须人工处理: " + script
                entry = '    ("%s", {"%s": "%s"}),' % (c_rel, ke, title)
                t = t[:m2.end(1)] + CRLF + entry + t[m2.end(1):]
                print("CFILES 登记（字典形）", script)
        else:
            entry = '    ("%s", ["%s"]),' % (c_rel, ke)
            if entry in t:
                print("CFILES 已登记，跳过", script)
                continue
            t = t[:m2.end(1)] + CRLF + entry + t[m2.end(1):]
            print("CFILES 登记", script)
        open(full(sp), "w", encoding="utf-8", newline="").write(t)
        seed_paths.append(sp)

    bm = bfile_map()
    seed_specs = []
    for zui, stages in (("谋杀", [(q, v, "不睦", "253.1") for q, v in mou_stages_full(ch)]),
                        ("厌魅", [("意图杀人", k_sha, "不道\\n不睦", "264"),
                                  ("意图杀人致伤", k_shang, "不道\\n不睦", "264"),
                                  ("意图杀人致死", si, "不道\\n不睦", "264"),
                                  ("意图致人疾苦", kb_sha, "-", "264"),
                                  ("意图致人疾苦致伤", kb_shang, "-", "264"),
                                  ("意图致人疾苦致死", si, "-", "264")]),
                        ("诅咒", [("意图杀人", k_sha, "不睦", "264"),
                                  ("意图杀人致伤", k_shang, "不睦", "264"),
                                  ("意图杀人致死", si, "不睦", "264"),
                                  ("意图致人疾苦", kb_sha, "-", "264"),
                                  ("意图致人疾苦致伤", kb_shang, "-", "264"),
                                  ("意图致人疾苦致死", si, "-", "264")])):
        pens = OrderedDict()
        for q, v, e, f in stages:
            pens.setdefault(pen(v), []).append((q, e, f))
        for p_, items in pens.items():
            seed_specs.append((zui, p_, items))
    b_touched = OrderedDict()
    for zui, p_, items in seed_specs:
        bp = bm.get(p_)
        assert bp, "刑罚文件缺失: " + p_
        L = read(bp)
        if any(cells(l) and cells(l)[0] == zui for l in L):
            continue
        rows = OrderedDict()
        for q, e, f in items:
            rows.setdefault((e, f), []).append("%s（%s）" % (ke, fold_q(q)))
        newrows = [TAB.join([zui, SEP.join(segs), e, f]) for (e, f), segs in rows.items()]
        at, pos, note = b_anchor_at(L, zui)
        assert at is not None, "B %s %s（插入位置需人工定）: %s" % (p_, note, bp)
        ins = (newrows + [""]) if pos == "before" else ([""] + newrows)
        write(bp, splice(L, [(at, ins)]))
        b_touched[bp] = 1
        print("B 播种 [%s %s]（%s）" % (zui, p_, note), bp)
    commit_if("%s%s 种子落格＋CFILES 登记：C 侧 %s 播种 谋杀%d+厌魅6+诅咒6 行%s；"
              "B 侧无同族罪块刑罚文件按需播种（同族锚优先、无则整组置于首个后继罪行块前）；"
              "sync_mousha.py/sync_yanmei.py CFILES 登记 %s%s"
              % (ke, subj_tag, c_rel, len(dn_vals),
                 "（主体表路由）" if ch["subj"] else "（目录 -.xml 完整名 %s）" % c_full, ke,
                 "（{客体: 表题} 字典形）" if ch["subj"] else ""),
              seed_paths + list(b_touched))

    # 3) 同步（plan → apply → verify ×2；谋杀落盘先提交再跑厌魅/诅咒——B/C 文件多罪块
    #    共存，sync_yanmei apply 要求目标文件无未提交改动，2026-12-20 流二千里 先例同款）
    def parse_changed(out):
        changed = set()
        for line in out.splitlines():
            if "无改动" in line or "SKIP" in line or "→" not in line:
                continue
            m = re.search(r"(src/.+\.xml)$", line.strip())
            if m:
                changed.add(m.group(1))
        return changed

    out_m = run_sync("sync_mousha.py", ["plan"])
    out_m += run_sync("sync_mousha.py", ["apply"])
    run_sync("sync_mousha.py", ["verify"])
    commit_if("%s%s 同步落盘·谋杀（add_mousha_beiyu 编排 sync_mousha plan→apply→verify 全过）："
              "B/C 投影按基准全量重算补 %s 行，其余客体零改动（verify 断言非目标行==HEAD）" % (ke, subj_tag, ke),
              sorted(parse_changed(out_m)))
    out_y = run_sync("sync_yanmei.py", ["plan"])
    out_y += run_sync("sync_yanmei.py", ["apply"])
    run_sync("sync_yanmei.py", ["verify"])
    commit_if("%s%s 同步落盘·厌魅/诅咒（add_mousha_beiyu 编排 sync_yanmei plan→apply→verify 全过）："
              "B/C 投影按基准全量重算补 %s 行，其余客体零改动（verify 断言非目标行==HEAD）" % (ke, subj_tag, ke),
              sorted(parse_changed(out_y)))


def main():
    args = [a for a in sys.argv[1:]]
    dry = "--dry" in args
    args = [a for a in args if a != "--dry"]
    if len(args) != 1 or not args[0]:
        print(__doc__)
        raise SystemExit(2)
    ke = args[0]
    sp = split_of(ke)
    if sp:
        print("参数为拆分链名，剥标记按基名执行: %s → %s" % (ke, sp[1]))
        ke = sp[1]
    cl = config_list()
    cindex(cl, ke)  # 序位检查前置（含拆分链剥标记）
    if ke not in CMAP:
        fail("客体不在本脚本 CMAP（5-尊卑相犯 落点未登记）: " + ke)
    c_rel, c_full = CMAP[ke]
    c_path = os.path.join(CTAB, c_rel)
    if not os.path.exists(full(c_path)):
        fail("C 落点文件不存在（新建须用户显式授权）: " + c_path)

    chains = derive_all(ke)
    print("---- 拆链 %d 条：%s" % (len(chains), " / ".join(ch["ke"] for ch in chains)))
    lx_path = lx_path_of(ke)
    lx_exists = os.path.exists(full(lx_path))
    if dry:
        if not lx_exists:
            print("[新建]", lx_path, "（%d 链二合一）" % len(chains))
            for l in lx_file_lines(chains, ke):
                print("   ", show(l))
    else:
        if not lx_exists:
            write(lx_path, lx_file_lines(chains, ke))
            print("新建", lx_path)
            commit_if("谋杀量刑表（%s）新建（二合一双表：%s；无刃差 3 行/刃差 6 行逐档交排，"
                      "从犯规则按档类照旧 预谋致伤 −1/−2 次要同值、致死 −1/−2/−3）；docs/ 不代入"
                      % (ke, " ＋ ".join('<x-table title="%s谋杀%s">' % (ch["subj"], ke)
                                        if ch["subj"] else "<x-table>" for ch in chains)),
                      [lx_path])
    for ch in chains:
        run_chain(ch, ke, c_rel, c_full, cl, dry)
    if dry and len(chains) > 1:
        print("（多链 dry 注：后链预览位基于磁盘现态，未计前链未落盘行；实跑逐链串行落格自动接排）")
    print("==== %s 一键落地完成（%s，共 %d 链）====" %
          (ke, "dry 预览" if dry else "落盘", len(chains)))


if __name__ == "__main__":
    main()
