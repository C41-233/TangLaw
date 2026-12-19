# -*- coding: utf-8 -*-
"""sync_ouda.py —— 殴打基准表 四处投影同步（sync-sentencing 可复用脚本）

以 `src/释义/量刑表/殴打/殴打量刑表（X）.xml` 两表（首表 情节|刑罚|法条 ＋ 矩阵 13 行）为基准
（读工作区现态——用户自并/改值随跑随取），同步 B/C/D/E 四处投影（其余行零改动）。
主体/客体从文件名括号词自动派生：`（主体殴客体）` → 主体+客体；`（客体）` → 无主体（客体独名，
如 见受业师族），无主体时词形自动退 bare 形（B 段=客体（标签）、D col1=客体、C 标题=对客体的犯罪）。

- B `src/附录/4-量刑表`：段形 `（主体犯）客体（标签复合折形）`（（用器物）/（用刃）摘内层括）。
  同刑罚文件内 同客体+十恶 `-`+同法条 并格追加（段序=基准行序）；该刑罚级无同键行 → 新行插在
  客体组末行（组=含 客体（…） 段的行）之后；刑罚文件按法定刑文件名自动定位；`无罪` 值不落 B
  （无罪行不落 4-量刑表 定规）→SKIP。
- C `src/附录/5-尊卑相犯`：自动定位唯一含 `<h2>…犯客体</h2>` 的文件，末尾追加
  `<h2>主体犯客体</h2>` + `<x-table title="主体对客体的犯罪">`（表头沿用文件末表 7/52/15/8/4）
  + 首表逐行镜像；**节前空行分隔**（</x-table> 与 <h2> 之间，c56b71e 教训）。既有节则逐格核对。
  找不到落点 → SKIP（不新建文件，铁律 2）。
- D `src/附录/3-罪刑表/8-斗讼律/1-殴打.xml`：定位唯一 `<h3>客体</h3>` 表，插入
  `主体殴客体(衬22)｜标签(衬50)｜刑罚(衬14)｜法条`（锚=col1 为 客体 或以 殴客体 结尾的组末行后）。
- E 转置七表 `src/释义/量刑表/殴打`：列义固定（之一=未伤手/未伤器/致伤手/致伤器/致血手/致血器/
  拔发手；之二=折齿族手/折二齿族手；之三=斫射兵刃/用刃致伤；之四=折肋手；之五=堕胎；
  之六=折跌手/二件手；殴杀=致死手足器物/致死用刃），行值=基准矩阵折行；插在 客体组末行
  （col2==客体 或以 殴客体 结尾）之后；格形（裸/垫宽）随锚行同列宽。

用法（仓库根执行；基准为必填参数）：
  python .claude/skills/sync-sentencing/scripts/sync_ouda.py plan  <基准.xml> [--cfile <C文件>]   # 只读预览
  python .claude/skills/sync-sentencing/scripts/sync_ouda.py apply <基准.xml> [--cfile <C文件>]   # 落盘（目标文件须无未提交改动）
  python .claude/skills/sync-sentencing/scripts/sync_ouda.py verify <基准.xml> [--cfile <C文件>]  # 校验（块==基准＋非本客体内容==HEAD＋段 1:1 不漂移）
  [--pad-width N]＝E 行值格统一垫宽 N（如 官贵垫格块传 12）；缺省随锚格形（锚格宽>值自然宽→按锚宽垫，
  锚格宽==值自然宽时不可辨——此时必须显式传，九品/良人 裸格块与 议贵者血脉/五品 垫格块即此两态）

基准变更（用户自并/改值）后重跑 plan → apply → verify。既有「本主体块」与基准不一致时 apply
拒写该层（不自动改写既有块，先人工核对）。SKIP＝需人工定，脚本不新建文件。限 官贵簇 h2-多节
C 形（2-议贵者.xml／3-九品以上官 树）；见受业师族嵌套叶文件 C 侧不适用（SKIP）。跨刑罚文件
段漂移（同段现于它刑罚文件）verify 报 FAIL。config/客体优先级.txt 只读报告（冻结区严禁代排改）。
"""
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

TAB = "\t"
CRLF = "\r\n"
SEP = "\\n"  # 单元格内字面 \n（两个字符）

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
DTAB = "src/附录/3-罪刑表/8-斗讼律/1-殴打.xml"
CTAB = "src/附录/5-尊卑相犯"
BTAB = "src/附录/4-量刑表"
ETAB = "src/释义/量刑表/殴打"
CFG = ".claude/skills/sync-sentencing/config/客体优先级.txt"
EF = ["殴打量刑表之一", "殴打量刑表之二", "殴打量刑表之三", "殴打量刑表之四",
      "殴打量刑表之五", "殴打量刑表之六", "殴杀量刑表"]
LADDER = ["笞一十", "笞二十", "笞三十", "笞四十", "笞五十",
          "杖六十", "杖七十", "杖八十", "杖九十", "杖一百",
          "徒一年", "徒一年半", "徒二年", "徒二年半", "徒三年",
          "流二千里", "流二千五百里", "流三千里", "绞", "斩"]
PEN_OK = set(LADDER) | {"皆" + x for x in LADDER} | {"无罪", "×"}
# 矩阵行键（凡人 13 行模板序，格内换行=字面 \n）；E 列义 = (矩阵行键短名, 列号)
MK = {"未伤": "未伤", "斫射": "斫射", "拔发": "拔人头发方寸以上", "致伤": "致伤",
      "致血": "致血从耳目出\\n致内损吐血", "灼烂": "灼烂皮肤",
      "折齿": "致折齿\\n致毁缺耳鼻\\n致眇一目\\n致折手足指\\n致破骨",
      "折二齿": "致折二齿以上\\n致折二指以上\\n致髡发", "折肋": "致折肋\\n致眇两目",
      "堕胎": "致堕胎", "折跌": "致折跌肢体\\n致瞎一目",
      "二件": "致折跌肢体二件以上\\n致笃疾\\n致断舌\\n致毁败生殖器官", "致死": "致死"}
E_COLS = {"殴打量刑表之一": [("未伤", 0), ("未伤", 1), ("致伤", 0), ("致伤", 1),
                            ("致血", 0), ("致血", 1), ("拔发", 0)],
          "殴打量刑表之二": [("折齿", 0), ("折二齿", 0)],
          "殴打量刑表之三": [("斫射", 4), ("致伤", 3)],
          "殴打量刑表之四": [("折肋", 0)],
          "殴打量刑表之五": [("堕胎", 0)],
          "殴打量刑表之六": [("折跌", 0), ("二件", 0)],
          "殴杀量刑表": [("致死", 0), ("致死", 3)]}


# ---------- 基础 ----------
def full(p):
    return os.path.join(ROOT, p)


def read(p):
    b = open(full(p), "rb").read()
    bom = b.startswith(bytes([239, 187, 191]))
    if bom:
        b = b[3:]
    assert b.count(b"\r\n") == b.count(b"\n") == b.count(b"\r"), "非纯 CRLF " + p
    return bom, b.decode("utf-8").split(CRLF)


def read_cfg():
    b = open(full(CFG), "rb").read()
    assert not b.startswith(bytes([239, 187, 191])), "config 不应带 BOM"
    assert b"\r" not in b, "config 应为 LF"
    return b.decode("utf-8").split("\n")


def write(p, bom, lines):
    open(full(p), "wb").write((bytes([239, 187, 191]) if bom else b"") + CRLF.join(lines).encode("utf-8"))


def head(p):
    r = subprocess.run(["git", "-C", ROOT, "show", "HEAD:" + p], capture_output=True)
    assert r.returncode == 0 and r.stdout, "git show HEAD 失败 " + p
    b = r.stdout
    if b.startswith(bytes([239, 187, 191])):
        b = b[3:]
    assert b.count(b"\r\n") == b.count(b"\n") == b.count(b"\r"), "HEAD 非纯 CRLF " + p
    return b.decode("utf-8").split(CRLF)


def git_status(p):
    return subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--", p],
                          capture_output=True).stdout.strip()


def dw(s):
    return sum(2 if ord(ch) > 0x7F else 1 for ch in s)


def pad(v, w):
    assert dw(v) <= w, (v, dw(v), w)
    return v + " " * (w - dw(v))


def cells(line):
    return [c.strip() for c in line.split(TAB) if c.strip()]


def show(line):
    return line.replace(TAB, "<T>").replace(SEP, "⏎")


def pen(s):
    return s[1:] if s.startswith("皆") else s


def mirror_form(v, anchor_cell):
    """格形随锚行同格：锚格有衬垫（宽>值宽）→ 按锚宽垫；锚格裸 → 裸写。"""
    w = dw(anchor_cell)
    return pad(v, w) if w > dw(anchor_cell.strip()) else v


def fold(lab):
    """B 段标签复合折形：（用器物）X → 用器物X、（用刃）X → 用刃X，其余逐字。"""
    m = re.fullmatch(r"（(用器物|用刃)）(.+)", lab)
    return m.group(1) + m.group(2) if m else lab


def mk_seg(b, lab):
    """B 段形：带（斗殴）/（故殴）标记的标签 → 标记在最前（（斗殴）（X犯）客体（未伤）形，
    双括形废除规 1ed5b13）；无标记 → （X犯）客体（折形）。"""
    m = re.fullmatch(r"（(斗殴|故殴)）(.+)", lab)
    if m:
        return "（" + m.group(1) + "）" + b.b_prefix + "（" + fold(m.group(2)) + "）"
    return b.b_prefix + "（" + fold(lab) + "）"


def discover_bfiles():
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


def strip_ours(lines, matcher):
    return [l for l in lines if not matcher(l)]


# ---------- 基准 ----------
class Baseline:
    def __init__(self, rel):
        assert rel.startswith("src/释义/量刑表/殴打/殴打量刑表（") and rel.endswith("）.xml"), \
            "基准路径形应为 src/释义/量刑表/殴打/殴打量刑表（X）.xml: " + rel
        self.rel = rel
        inner = rel[rel.index("（") + 1:rel.rindex("）")]
        if "殴" in inner:
            k = inner.index("殴")
            self.subject, self.object = inner[:k], inner[k + 1:]
        else:
            self.subject, self.object = "", inner
        self.b_prefix = ("（" + self.subject + "犯）" if self.subject else "") + self.object
        self.c_h2 = (self.subject + "犯" if self.subject else "") + self.object
        self.d_col1 = (self.subject + "殴" if self.subject else "") + self.object
        self.e_col2 = self.d_col1
        bom, L = read(rel)
        i1 = next(i for i, l in enumerate(L) if l == "<x-table>")
        j1 = next(i for i, l in enumerate(L) if l == "</x-table>")
        self.ft = []  # (标签, 刑罚, 法条)
        for l in L[i1 + 2:j1]:
            c = cells(l)
            assert len(c) == 3 and re.fullmatch(r"\d+(\.\d+)?", c[2]), "首表行异常: " + l[:50]
            assert c[1] in PEN_OK, "刑罚词外: " + c[1]
            self.ft.append((c[0], c[1], c[2]))
        assert self.ft, "首表无行"
        i2 = j1 + 2
        j2 = next(i for i, l in enumerate(L) if i > j1 and l == "</x-table>")
        self.mt = {}
        for l in L[i2 + 2:j2]:
            c = cells(l)
            assert len(c) == 6, "矩阵行列数异常: " + l[:50]
            self.mt[c[0]] = c[1:]
        assert len(self.mt) == 13 and all(k in self.mt for k in MK.values()), \
            "矩阵应为 13 行凡人模板: %d" % len(self.mt)

    def e_fold(self, name):
        return [self.mt[MK[key]][j] for key, j in E_COLS[name]]


def locate_cfile(b, override):
    if override:
        return override, None
    pat = re.compile(r"^<h2>[^<]*犯" + re.escape(b.object) + r"</h2>$")
    title = '<x-table title="' + (b.subject + "对" if b.subject else "对") + b.object + '的犯罪">'
    h2hits, leafhits = [], []
    for dirpath, _d, files in os.walk(os.path.join(ROOT, CTAB)):
        for fn in files:
            if not fn.endswith(".xml"):
                continue
            p = os.path.relpath(os.path.join(dirpath, fn), ROOT).replace(os.sep, "/")
            L = read(p)[1]
            if any(pat.match(l) for l in L):
                h2hits.append(p)
            elif title in L and sum(1 for l in L if l.startswith("<x-table")) == 1:
                leafhits.append(p)                     # 单表叶文件形（如 2-（奴婢犯）良人.xml）
    if h2hits and leafhits:
        return None, ["C h2 形与单表叶文件形并存，需人工定: %r / %r" % (h2hits, leafhits)]
    if h2hits:
        assert len(h2hits) == 1, "C 落点文件不唯一: %r" % h2hits
        return h2hits[0], None
    if leafhits:
        assert len(leafhits) == 1, "C 叶文件不唯一: %r" % leafhits
        return leafhits[0], None
    return None, ["C 无 h2 犯客体 节文件、亦无单表叶文件——落点需人工定，SKIP（不新建文件）"]


def b_plan(b):
    by_pen = {}
    for lab, val, f in b.ft:
        if pen(val) == "无罪":
            continue
        by_pen.setdefault(pen(val), []).append((lab, f))
    plan, skips, notes = {}, [], {}
    bfiles = discover_bfiles()
    for name, labf in by_pen.items():
        p = bfiles.get(name)
        if p is None:
            skips.append("B 无刑罚文件「%s」，%d 行 SKIP" % (name, len(labf)))
            continue
        assert len(set(f for _l, f in labf)) == 1, "同刑罚值法条不一: " + name
        bom, L = read(p)
        grp = re.compile(r"^(?:（(?:斗殴|故殴)）)?(?:（[^（）]*犯）)?" + re.escape(b.object) + r"（.+")
        rows = []
        for i, l in enumerate(L):
            c = cells(l)
            if c and c[0] == "殴打" and any(grp.fullmatch(s) for s in c[1].split(SEP)):
                rows.append((i, c))
        segs = [mk_seg(b, lab) for lab, _f in labf]
        if not rows:
            skips.append("B %s 无 客体组行（插入位置需人工定），%d 段 SKIP" % (p, len(segs)))
            continue
        keys = [(i, c) for i, c in rows if len(c) == 4 and c[2] == "-" and c[3] == labf[0][1]]
        if keys:
            assert len(keys) == 1, "同键行不唯一 %s: %r" % (p, [c[1][:40] for _i, c in keys])
            plan[p] = {"mode": "merge", "idx": keys[0][0], "segs": segs, "pen": name}
        else:
            plan[p] = {"mode": "insert", "anchor": rows[-1][0], "segs": segs, "pen": name,
                       "row": TAB.join(["殴打", SEP.join(segs), "-", labf[0][1]])}
        if any(s in cells(L[i])[1].split(SEP) for i, _c in rows for s in segs):
            notes.setdefault(p, []).append("已含本主体段（幂等核对）")
    return plan, skips, notes


def c_plan(b, cfile):
    if cfile is None:
        return None, []
    bom, L = read(cfile)
    want = [["殴打", lab, val, "-", f] for lab, val, f in b.ft]
    if not any(l.startswith("<h2>") for l in L):           # 单表叶文件形：整文件即本客体表
        i = next(k for k, l in enumerate(L) if l.startswith("<x-table"))
        j = next(k for k in range(i, len(L)) if L[k] == "</x-table>")
        got = [cells(x) for x in L[i + 2:j]]
        return {"mode": "leafcheck", "span": (i, j), "got": got, "want": want}, None
    hits = [i for i, l in enumerate(L) if l == "<h2>" + b.c_h2 + "</h2>"]
    if hits:
        assert len(hits) == 1, "C 既有节不唯一 " + cfile
        i = hits[0]
        assert L[i + 1] == "" and L[i + 2].startswith("<x-table"), "既有节结构异常 " + cfile
        j = next(k for k in range(i + 2, len(L)) if L[k] == "</x-table>")
        assert cells(L[i + 3]) == ["罪行", "*", "法定刑", "十恶", "法条"], "既有节表头异常 " + cfile
        got = [cells(l) for l in L[i + 4:j]]
        return {"mode": "check", "span": (i, j), "got": got, "want": want}, None
    t = max(i for i, l in enumerate(L) if l.startswith("<x-table"))
    hdr_line = L[t + 1]
    assert [dw(x) for x in hdr_line.split(TAB)] == [7, 52, 15, 8, 4], "C 表头列宽应 7/52/15/8/4: %r" % hdr_line
    title = (b.subject + "对" if b.subject else "对") + b.object + "的犯罪"
    rows = [TAB.join([pad("殴打", 7), pad(lab, 52), pad(val, 15), pad("-", 8), f])
            for lab, val, f in b.ft]
    block = ["<h2>" + b.c_h2 + "</h2>", "",
             '<x-table title="' + title + '">', hdr_line] + rows + ["</x-table>"]
    return {"mode": "append", "block": block, "want": want}, None


def d_plan(b):
    bom, L = read(DTAB)
    hits = [i for i, l in enumerate(L) if l == "<h3>" + b.object + "</h3>"]
    if not hits:
        return None, ["D 无 <h3>%s</h3> 节，SKIP（插入位置需人工定）" % b.object]
    assert len(hits) == 1, "D h3 节不唯一: %r" % hits
    t1 = next(i for i in range(hits[0], len(L)) if L[i].startswith("<x-table"))
    t2 = next(i for i in range(t1, len(L)) if L[i] == "</x-table>")
    rows = list(range(t1 + 2, t2))
    gidx = [i for i in rows if (cells(L[i])[0] == b.object or cells(L[i])[0].endswith("殴" + b.object))]
    want_cells = [[b.d_col1, lab, val, f] for lab, val, f in b.ft]
    if not gidx:
        return None, ["D %s 表内无 客体组行（插入位置需人工定），%d 行 SKIP" % (b.object, len(want_cells))]
    anchor = gidx[-1]
    aw = L[anchor].split(TAB)
    assert len(aw) == 4, "D 锚行列数异常: %r" % L[anchor][:60]
    want_lines = [TAB.join([mirror_form(b.d_col1, aw[0]), mirror_form(lab, aw[1]),
                            mirror_form(val, aw[2]), f]) for lab, val, f in b.ft]
    ours = [i for i in rows if cells(L[i])[0] == b.d_col1]
    if ours:
        got = [cells(L[i]) for i in ours]
        return {"mode": "check", "got": got, "want_cells": want_cells}, None
    return {"mode": "insert", "anchor": gidx[-1], "rows": want_lines, "want_cells": want_cells}, None


def e_plan(b, padw=None):
    plan, skips = {}, []
    for name in EF:
        p = ETAB + "/" + name + ".xml"
        bom, L = read(p)
        gidx = [i for i, l in enumerate(L)
                if len(cells(l)) >= 2 and (cells(l)[1] == b.object or cells(l)[1].endswith("殴" + b.object))]
        ours = [i for i, l in enumerate(L) if cells(l)[:2] == [b.object, b.e_col2]]
        if not gidx:
            skips.append("E %s 无 客体组行，SKIP（插入位置需人工定）" % name)
            continue
        want = b.e_fold(name)
        if ours:
            assert len(ours) == 1, "E %s 本主体行应恰 1: %d" % (name, len(ours))
            plan[name] = {"p": p, "mode": "check", "idx": ours[0],
                          "got": cells(L[ours[0]])[2:], "want": want}
        else:
            a = gidx[-1]
            acells = L[a].split(TAB)[2:]
            assert len(acells) == len(want), "E %s 锚行列数 %d != 期望 %d" % (name, len(acells), len(want))
            vals = [pad(v, padw) if padw else mirror_form(v, ac) for v, ac in zip(want, acells)]
            plan[name] = {"p": p, "mode": "insert", "anchor": a, "want": want,
                          "row": TAB.join([b.object, b.e_col2] + vals)}
    return plan, skips


# ---------- 汇总 ----------
def load_all(b, override, padw=None):
    bp, bs, bn = b_plan(b)
    bn = ["%s %s" % (p, n) for p, ns in bn.items() for n in ns]
    cfile, cs0 = locate_cfile(b, override)
    cp, cs1 = c_plan(b, cfile)
    dp, ds = d_plan(b)
    ep, es = e_plan(b, padw)
    return bp, bs + bn, cp, (cs0 or []) + (cs1 or []), dp, ds, ep, es, cfile


def report_skips(*lists):
    for s in [x for lst in lists if lst for x in lst]:
        print("SKIP", s)


# ---------- 三个动作 ----------
def plan_cmd(b, override, padw=None):
    bp, bn, cp, cs, dp, ds, ep, es, cfile = load_all(b, override, padw)
    print("基准 %s：主体=%s 客体=%s；首表 %d 行 @%s；矩阵 13 行" %
          (b.rel, b.subject or "（无）", b.object, len(b.ft), b.ft[0][2]))
    report_skips(bn, cs, ds, es)
    for p, d in bp.items():
        bom, L = read(p)
        if d["mode"] == "merge":
            cur = cells(L[d["idx"]])[1].split(SEP)
            miss = [s for s in d["segs"] if s not in cur]
            print("== B [%s] %s：并格行 %s" % (d["pen"], p, "已含全部段" if not miss else "追加 " + show(SEP.join(miss))))
        else:
            print("== B [%s] %s：组末行（%d）后新行 %s" % (d["pen"], p, d["anchor"] + 1, show(d["row"])))
    if cp is not None and cp["mode"] == "append":
        print("== C %s：末尾追加节（节前空行）" % cfile)
        for l in cp["block"]:
            print("  +", show(l))
    elif cp is not None:
        same = cp["got"] == cp["want"]
        print("== C %s：既有节 %s" % (cfile, "已一致" if same else "与基准不一致（apply 拒写，先人工核对）"))
        if not same:
            for g in cp["got"]:
                print("  -", show(TAB.join(g)))
            for w in cp["want"]:
                print("  +", show(TAB.join(w)))
    if dp is not None and dp["mode"] == "insert":
        print("== D：h3 %s 组末行（%d）后 +%d 行" % (b.object, dp["anchor"] + 1, len(dp["rows"])))
        for l in dp["rows"]:
            print("  +", show(l))
    elif dp is not None:
        same = dp["got"] == dp["want_cells"]
        print("== D：既有行 %s" % ("已一致" if same else "与基准不一致（apply 拒写，先人工核对）"))
        if not same:
            for g in dp["got"]:
                print("  -", show(TAB.join(g)))
            for w in dp["want_cells"]:
                print("  +", show(TAB.join(w)))
    for name in EF:
        d = ep[name]
        if d["mode"] == "insert":
            print("== E %s：组末行（%d）后 %s" % (name, d["anchor"] + 1, show(d["row"])))
        else:
            same = d["got"] == d["want"]
            print("== E %s：既有行 %s" % (name, "已一致" if same else
                                          "与基准不一致（apply 拒写）: %r vs %r" % (d["got"], d["want"])))
    hit = [i + 1 for i, l in enumerate(read_cfg()) if l == b.object]
    print("config 客体「%s」：%s（冻结区只读，不代排改）" %
          (b.object, ("第 %d 位" % hit[0]) if hit else "未收录——如需排序请用户示下"))


def apply_cmd(b, override, padw=None):
    bp, bn, cp, cs, dp, ds, ep, es, cfile = load_all(b, override, padw)
    report_skips(bn, cs, ds, es)
    tgts = list(bp) + ([cfile] if cp else []) + ([DTAB] if dp else []) + [d["p"] for d in ep.values()]
    for p in dict.fromkeys(tgts):
        assert git_status(p) == b"", "目标文件有未提交改动，先提交或还原: " + p
    for p, d in bp.items():
        bom, L = read(p)
        if d["mode"] == "merge":
            toks = L[d["idx"]].split(TAB)
            slots = [k for k, t in enumerate(toks) if t.strip()]
            cur = toks[slots[1]].strip().split(SEP)
            miss = [s for s in d["segs"] if s not in cur]
            if not miss:
                print("B 无改动", p)
                continue
            newv = SEP.join(cur + miss)
            oldw = dw(toks[slots[1]])
            toks[slots[1]] = pad(newv, oldw) if oldw >= dw(newv) else newv
            L[d["idx"]] = TAB.join(toks)
            write(p, bom, L)
            print("B [%s] 并格 +%d 段" % (d["pen"], len(miss)), p)
        else:
            L.insert(d["anchor"] + 1, d["row"])
            write(p, bom, L)
            print("B [%s] 组末新行" % d["pen"], p)
    if cp is not None and cp["mode"] == "append":
        bom, L = read(cfile)
        assert L[-1] == "" and L[-2] == "</x-table>", "C 文件尾形异常（应 </x-table>＋尾空行） " + cfile
        write(cfile, bom, L[:-1] + [""] + cp["block"] + [""])
        print("C 追加节 %d 行（节前空行）" % len(cp["block"]), cfile)
    elif cp is not None:
        assert cp["got"] == cp["want"], "C 既有节与基准不一致（apply 拒写，先人工核对）: " + cfile
        print("C 无改动", cfile)
    if dp is not None and dp["mode"] == "insert":
        bom, L = read(DTAB)
        L[dp["anchor"] + 1:dp["anchor"] + 1] = dp["rows"]
        write(DTAB, bom, L)
        print("D +%d 行" % len(dp["rows"]), DTAB)
    elif dp is not None:
        assert dp["got"] == dp["want_cells"], "D 既有行与基准不一致（apply 拒写，先人工核对）"
        print("D 无改动", DTAB)
    for name in EF:
        d = ep[name]
        if d["mode"] == "insert":
            bom, L = read(d["p"])
            L.insert(d["anchor"] + 1, d["row"])
            write(d["p"], bom, L)
            print("E %s 组末新行" % name, d["p"])
        else:
            assert d["got"] == d["want"], "E %s 既有行与基准不一致（apply 拒写）: %r vs %r" % (
                name, d["got"], d["want"])
            print("E %s 无改动" % name)


def verify_cmd(b, override, padw=None):
    bp, bn, cp, cs, dp, ds, ep, es, cfile = load_all(b, override, padw)
    report_skips(bn, cs, ds, es)
    # B：段 1:1 且不漂移；非本主体行 == HEAD
    seg2val = {}
    for lab, val, f in b.ft:
        if pen(val) != "无罪":
            seg2val[mk_seg(b, lab)] = pen(val)
    allsegs = list(seg2val)
    for p in discover_bfiles().values():
        bom, L = read(p)
        m = lambda l: len(cells(l)) >= 2 and any(s in cells(l)[1].split(SEP) for s in allsegs)
        touched = [l for l in L if m(l)]
        if not touched:
            continue
        name = re.sub(r"^\d+-", "", os.path.basename(p)[:-4])
        for l in touched:
            for s in [x for x in cells(l)[1].split(SEP) if x in seg2val]:
                assert seg2val[s] == name, "B 段漂移（段现于它刑罚文件）: %s @%s 应 @%s" % (s, name, seg2val[s])
        if p in bp:
            d = bp[p]
            mine = [x for x in touched if any(s in cells(x)[1].split(SEP) for s in d["segs"])]
            got = []
            for l in mine:
                got += [x for x in cells(l)[1].split(SEP) if x in d["segs"]]
            assert len(got) == len(d["segs"]) and set(got) == set(d["segs"]), "B 段缺/重 %s: %r" % (p, got)
        assert strip_ours(L, m) == strip_ours(head(p), m), "非本主体行被改 " + p
        print("B OK", p, len(touched), "行")
    if cp is not None:
        bom, L = read(cfile)
        if cp["mode"] == "leafcheck":
            i, j = cp["span"]
            assert [cells(x) for x in L[i + 2:j]] == cp["want"], "C 叶表落后于基准（先 apply）: " + cfile
            assert L == head(cfile), "C 叶文件被改 " + cfile
            print("C OK（叶）", cfile, j - i - 2, "行")
        else:
            h2line = "<h2>" + b.c_h2 + "</h2>"
            i = next(k for k, l in enumerate(L) if l == h2line)
            j = next(k for k in range(i, len(L)) if L[k] == "</x-table>")
            assert L[i + 1] == "", "C 节前缺空行 " + cfile
            assert [cells(x) for x in L[i + 4:j]] == cp["want"], "C 节落后于基准（先 apply）: " + cfile

            def cut(lines):
                a = next((k for k, l in enumerate(lines) if l == h2line), None)
                if a is None:
                    return lines
                z = next(k for k in range(a, len(lines)) if lines[k] == "</x-table>")
                return lines[:a] + lines[z + 1:]
            assert cut(L) == cut(head(cfile)), "C 非本节内容被改 " + cfile
            print("C OK", cfile, j - i - 4, "行")
    if dp is not None:
        bom, L = read(DTAB)
        m = lambda l: cells(l) and cells(l)[0] == b.d_col1
        mine = [l for l in L if m(l)]
        assert [cells(l) for l in mine] == dp["want_cells"], "D 行落后于基准（先 apply）"
        assert strip_ours(L, m) == strip_ours(head(DTAB), m), "非本主体行被改 " + DTAB
        print("D OK", len(mine), "行")
    for name in EF:
        d = ep[name]
        bom, L = read(d["p"])
        m = lambda l: len(cells(l)) >= 2 and cells(l)[0] == b.object and cells(l)[1] == b.e_col2
        mine = [l for l in L if m(l)]
        assert len(mine) == 1, "E %s 本主体行应恰 1: %d" % (name, len(mine))
        assert cells(mine[0])[2:] == d["want"], "E %s 落后于基准（先 apply）: %r vs %r" % (
            name, cells(mine[0])[2:], d["want"])
        assert strip_ours(L, m) == strip_ours(head(d["p"]), m), "非本主体行被改 " + d["p"]
        print("E OK", name, len(d["want"]), "格")
    print("VERIFY OK：基准 %d 行 ↔ B/C/D/E 四投影一致；非本主体内容==HEAD" % len(b.ft))


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else ""
    rel = None
    padw = None
    override = None
    k = 1
    while k < len(args):
        if args[k] == "--cfile":
            override = args[k + 1]
            k += 2
        elif args[k] == "--pad-width":
            padw = int(args[k + 1])
            k += 2
        else:
            assert rel is None, "多余参数: " + args[k]
            rel = args[k]
            k += 1
    if cmd not in ("plan", "apply", "verify") or rel is None:
        print(__doc__)
        raise SystemExit(2)
    assert os.path.exists(full(rel)), "基准文件不存在: " + rel
    b = Baseline(rel)
    if cmd == "plan":
        plan_cmd(b, override, padw)
    elif cmd == "apply":
        apply_cmd(b, override, padw)
    else:
        verify_cmd(b, override, padw)


if __name__ == "__main__":
    try:
        main()
    except AssertionError as e:
        print("FAIL:", e)
        raise SystemExit(1)
