# -*- coding: utf-8 -*-
"""sync_ouda.py —— 殴打基准表 四投影全量同步（sync-sentencing 可复用脚本）

以 `src/释义/量刑表/殴打/殴打量刑表（X）.xml` 工作区现态（上表＋下表矩阵）为唯一基准，
对 B 4-量刑表 / C 5-尊卑相犯 / D 3-罪刑表 8-斗讼律/1-殴打.xml / E 转置七表
做该客体的**全量同步**：每次运行不判断“改了什么”，一律按基准重算该客体的完整期望状态，
逐格比对后改写差异（一致则零写入，幂等）。

- 首表：3 列 情节|刑罚|法条 或 4 列 情节|刑罚|十恶|法条（十恶列缺省 '-'）
- 下表矩阵：13 行×6 列凡人模板（单表型无下表 → E SKIP）
- B `4-量刑表`：首表每行（无罪不落）→ 刑罚文件（皆X→X）；段形=标记前置+
  （（主体犯）客体（复合折形：用器物/用刃去内层括））；未伤单行裸写主体
  （该刑罚文件内该客体仅未伤一行时写裸主体）；同（刑罚文件, 十恶, 法条）并格一行，段序=基准行序
- C `5-尊卑相犯`：行=殴打|情节|刑罚|十恶|法条（情节逐字照基准；基准仅 1 行 未伤 → 情节 `*`），
  行序=基准行序；块定位=殴打行块（表头 罪行|*|法定刑|十恶|法条）按 h2/叶文件标题/路径/word
  唯一评分匹配（--cfile 可指定文件）
- D `1-殴打.xml`：行=客体|情节|刑罚|[十恶]|法条（表头含十恶列才写十恶），行序=基准行序
- E 转置七表：行值=矩阵对应格原值（E_COLS 列义折行）；之三第4列（用刃致伤）首表有 致折伤 档
  且 致伤格==未伤格（用刃致伤不分化）时按转置表合并既裁复合形
  （未伤段＋折伤段（致折伤）（斗殴/故殴 标记随首表；未伤段无罪标（未折伤）））；
  带主体族命中同客体通配行（客体|*，多主体同值合并承载，如 子|*）视为已满足不插行
- 仅动该客体行/段；既有行槽位替换保留 Tab 骨架（短于原格补空），行数变按同块模板行重建；
  其它内容零改动；不新建文件
- apply 要求目标文件无未提交改动（同一命令运行内已写文件豁免）；verify 逐格复核；
  定位失败/不唯一 → FAIL
- 多客体合并基准：基准文件名（X）内 X 命中 MULTI_OBJ 映射时，按映射客体列表展开，
  逐客体顺序执行全量同步（每客体独立 plan/apply/verify，退出码取各客体最大值；
  apply 按序写盘、后续客体基于已更新磁盘重算）。映射表 MULTI_OBJ 手工维护：
  新增合并基准时在表内登记 文件名（X）原文 → 客体列表

用法（仓库根执行）：
  python .claude/skills/sync-sentencing/scripts/sync_ouda.py plan   <基准.xml> [--cfile <C文件>]
  python .claude/skills/sync-sentencing/scripts/sync_ouda.py apply  <基准.xml> [--cfile <C文件>]
  python .claude/skills/sync-sentencing/scripts/sync_ouda.py verify <基准.xml> [--cfile <C文件>]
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

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
BTAB = "src/附录/4-量刑表"
CTAB = "src/附录/5-尊卑相犯"
DTAB = "src/附录/3-罪刑表/8-斗讼律/1-殴打.xml"
ETAB = "src/释义/量刑表/殴打"
CFG = ".claude/skills/sync-sentencing/config/客体优先级.txt"
EF = ["殴打量刑表之一", "殴打量刑表之二", "殴打量刑表之三", "殴打量刑表之四",
      "殴打量刑表之五", "殴打量刑表之六", "殴杀量刑表"]

LADDER = ["笞一十", "笞二十", "笞三十", "笞四十", "笞五十",
          "杖六十", "杖七十", "杖八十", "杖九十", "杖一百",
          "徒一年", "徒一年半", "徒二年", "徒二年半", "徒三年",
          "流二千里", "流二千五百里", "流三千里", "绞", "斩"]
PEN_OK = set(LADDER) | {"皆" + x for x in LADDER} | {"无罪", "加役流", "皆加役流"}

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

# 单基准文件 → 多客体映射（合并基准；键=文件名（X）内原文，值=客体展开列表，按序逐客体全量同步）
MULTI_OBJ = {
    "弟妹、兄弟之子孙、外孙": ["弟妹", "兄弟之子", "兄弟之孙", "外孙"],
}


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


def write(p, bom, lines):
    open(full(p), "wb").write((bytes([239, 187, 191]) if bom else b"") + CRLF.join(lines).encode("utf-8"))


def git_status(p):
    return subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--", p],
                          capture_output=True).stdout.strip()


def cells(line):
    return [c.strip() for c in line.split(TAB) if c.strip()]


def dw(s):
    return sum(2 if ord(ch) > 0x7F else 1 for ch in s)


def pad(v, w):
    assert dw(v) <= w, (v, dw(v), w)
    return v + " " * (w - dw(v))


def slot_replace(line, values):
    """槽位替换：保留原行 Tab 骨架与各格宽度（新值短/等宽则补空格至原槽宽，超宽不补）。"""
    toks = line.split(TAB)
    slots = [k for k, t in enumerate(toks) if t.strip()]
    assert len(slots) == len(values), (len(slots), len(values), line[:80])
    for k, v in zip(slots, values):
        oldw = dw(toks[k])
        toks[k] = pad(v, oldw) if oldw >= dw(v) else v
    return TAB.join(toks)


def show(line):
    return line.replace(TAB, "<T>").replace(SEP, "⏎")


def fold(lab):
    """B 段标签复合折形：（用器物）X → 用器物X、（用刃）X → 用刃X，其余逐字。"""
    m = re.fullmatch(r"（(用器物|用刃)）(.+)", lab)
    return m.group(1) + m.group(2) if m else lab


def mk_seg(b, lab):
    """B 段形：带（斗殴）/（故殴）标记的标签 → 标记在最前；无标记 → （X犯）客体（折形）。"""
    m = re.fullmatch(r"（(斗殴|故殴)）(.+)", lab)
    if m:
        return "（" + m.group(1) + "）" + b.b_prefix + "（" + fold(m.group(2)) + "）"
    return b.b_prefix + "（" + fold(lab) + "）"


def discover_bfiles():
    out = {}
    for dirpath, _d, files in os.walk(full(BTAB)):
        for fn in files:
            if not fn.endswith(".xml"):
                continue
            name = re.sub(r"^\d+-", "", fn[:-4])
            p = os.path.relpath(os.path.join(dirpath, fn), ROOT).replace(os.sep, "/")
            assert name not in out, "4-量刑表 刑罚文件名重复: " + name
            out[name] = p
    return out


# ---------- 基准 ----------
def inner_name(rel):
    r = rel.replace("\\", "/")
    if os.path.isabs(r):
        r = os.path.relpath(r, ROOT).replace(os.sep, "/")
    m = re.fullmatch(r"src/释义/量刑表/殴打/殴打量刑表（(.+)）\.xml", r)
    assert m, "基准路径形应为 src/释义/量刑表/殴打/殴打量刑表（X）.xml: " + r
    return r, m.group(1)


class Baseline:
    def __init__(self, rel, obj=None):
        self.rel, inner = inner_name(rel)
        if obj is not None:
            # 多客体映射展开：按映射客体重建词形（合并基准皆无主体侧，客体不应含「殴」）
            assert "殴" not in obj, "多客体映射客体不应含主体侧: " + obj
            inner = obj
        if "殴" in inner:
            k = inner.index("殴")
            self.subject, self.object = inner[:k], inner[k + 1:]
        else:
            self.subject, self.object = "", inner
        self.b_obj = self.object
        if not self.subject:
            if self.object in ("子之妻", "孙之妻"):
                self.b_obj = "子孙之妻"  # B 层合并词形（承载 子之妻/孙之妻 两代）
            elif self.object in ("子之妾", "孙之妾"):
                self.b_obj = "子孙之妾"
        self.b_prefix = ("（" + self.subject + "犯）" if self.subject else "") + self.b_obj
        self.c_h2 = (self.subject + "犯" if self.subject else "") + self.object
        self.d_col1 = (self.subject + "殴" if self.subject else "") + self.object
        self.e_col2 = self.d_col1 if self.subject else "*"
        bom, L = read(rel)
        i1 = next(i for i, l in enumerate(L) if l == "<x-table>")
        j1 = next(i for i in range(i1 + 1, len(L)) if L[i] == "</x-table>")
        hdr = cells(L[i1 + 1])
        self.has_evil = hdr == ["情节", "刑罚", "十恶", "法条"]
        assert self.has_evil or hdr == ["情节", "刑罚", "法条"], "首表表头异常: %r" % (hdr,)
        self.ft = []  # (情节, 刑罚, 十恶, 法条)
        for l in L[i1 + 2:j1]:
            if not l.strip():
                continue
            c = cells(l)
            if self.has_evil:
                assert len(c) == 4, "首表行列数异常: " + l[:50]
                lab, val, ev, art = c
            else:
                assert len(c) == 3, "首表行列数异常: " + l[:50]
                lab, val, art = c
                ev = "-"
            assert val in PEN_OK, "刑罚词外: " + val
            assert re.fullmatch(r"\d+(\.\d+)?", art), "法条列异常: " + l[:50]
            self.ft.append((lab, val, ev, art))
        assert self.ft, "首表无行"
        tabs = [i for i, l in enumerate(L) if l == "<x-table>"]
        self.mt = None
        if len(tabs) >= 2:
            i2 = tabs[1]
            j2 = next(i for i in range(i2 + 1, len(L)) if L[i] == "</x-table>")
            mh = cells(L[i2 + 1])
            assert len(mh) == 6, "矩阵表头列数异常: " + L[i2 + 1][:50]
            mt = {}
            for l in L[i2 + 2:j2]:
                if not l.strip():
                    continue
                c = cells(l)
                assert len(c) == 6, "矩阵行列数异常: " + l[:50]
                mt[c[0]] = c[1:]
            assert len(mt) == 13 and all(k in mt for k in MK.values()), \
                "矩阵应为 13 行凡人模板: %d" % len(mt)
            self.mt = mt


# ---------- B 4-量刑表 ----------
def b_is_mine(b, s):
    if s == b.b_prefix:
        return True
    return re.fullmatch(r"(?:（(?:斗殴|故殴)）)?" + re.escape(b.b_prefix) + r"（.*", s) is not None


def seg_obj(b, s):
    """任一主体该客体的段（含裸写主体）。"""
    if s == b.b_obj:
        return True
    return re.fullmatch(r"(?:（(?:斗殴|故殴)）)?(?:（[^（）]*犯）)?" + re.escape(b.b_obj) + r"（.*",
                        s) is not None


def b_desired(b):
    bfiles = discover_bfiles()
    bare_w = False  # 该族是否有「未伤单行裸写主体」的历史形（8 个老亲属族）
    for p0 in bfiles.values():
        bom0, L0 = read(p0)
        if any(cells(l) and cells(l)[0] == "殴打" and len(cells(l)) == 4 and
               b.b_prefix in cells(l)[1].split(SEP) for l in L0):
            bare_w = True
            break
    byfile = OrderedDict()
    for lab, val, ev, art in b.ft:
        if val == "无罪":
            continue
        pen = val[1:] if val.startswith("皆") else val
        p = bfiles.get(pen)
        assert p, "B 无刑罚文件「%s」（基准 %s）" % (pen, b.rel)
        byfile.setdefault(p, []).append((lab, ev, art))
    out = OrderedDict()
    for p, rows in byfile.items():
        sole = len(rows) == 1
        groups = OrderedDict()
        for lab, ev, art in rows:
            seg = b.b_prefix if (lab == "未伤" and sole and bare_w) else mk_seg(b, lab)
            groups.setdefault(((ev if b.has_evil else None), art), []).append(seg)
        out[p] = groups
    return out


def b_reconcile_file(b, p, lines, groups):
    idxs = [i for i, l in enumerate(lines)
            if cells(l) and cells(l)[0] == "殴打" and len(cells(l)) == 4]
    if not idxs:
        if groups:
            raise AssertionError("B 无 殴打行，无法定位插入位置: " + p)
        return lines, 0
    recs = OrderedDict()
    for i in idxs:
        c = cells(lines[i])
        segs = c[1].split(SEP)
        recs[i] = {"c": c, "segs": segs,
                   "mine": set(j for j, s in enumerate(segs) if b_is_mine(b, s)),
                   "obj": any(seg_obj(b, s) for s in segs),
                   "action": None}
    placed = set()
    # pass 1：含本主体段的行按期望重接/剔除
    for i in idxs:
        r = recs[i]
        if not r["mine"]:
            continue
        key = ((r["c"][2] if b.has_evil else None), r["c"][3])
        if key in groups and key not in placed:
            new_mine = groups[key]
            placed.add(key)
            out_segs = []
            done = False
            for j, s in enumerate(r["segs"]):
                if j in r["mine"]:
                    if not done:
                        out_segs.extend(new_mine)
                        done = True
                else:
                    out_segs.append(s)
            if out_segs != r["segs"]:
                r["action"] = ["殴打", SEP.join(out_segs), r["c"][2], r["c"][3]]
        else:
            out_segs = [s for j, s in enumerate(r["segs"]) if j not in r["mine"]]
            if out_segs:
                r["action"] = ["殴打", SEP.join(out_segs), r["c"][2], r["c"][3]]
            else:
                # 本族段占满整行：若 groups 存在同法条、未落实且段集恰为本行原段集的键，
                # 即整行仅十恶键变化 → 直接槽位替换（不拆删行+插行；唯一行场景无锚会 FAIL）
                swap = next((k for k, v in groups.items()
                             if k not in placed and k[1] == r["c"][3] and v == r["segs"]), None)
                if swap is not None:
                    r["action"] = ["殴打", SEP.join(r["segs"]),
                                   (swap[0] if swap[0] is not None else r["c"][2]), r["c"][3]]
                    placed.add(swap)
                else:
                    r["action"] = "del"
    # pass 2：尚未落实的期望键 → 并入同键客体行，或按锚行新建
    inserts = OrderedDict()
    for key, segs_new in groups.items():
        if key in placed:
            continue
        tgt = None
        for i in idxs:
            r = recs[i]
            if r["action"] == "del":
                continue
            if ((r["c"][2] if b.has_evil else None), r["c"][3]) == key and r["obj"]:
                tgt = r
                break
        if tgt is not None:
            cur = tgt["action"][1].split(SEP) if tgt["action"] else tgt["segs"]
            tgt["action"] = ["殴打", SEP.join(cur + segs_new), tgt["c"][2], tgt["c"][3]]
            placed.add(key)
            continue
        anchor = None
        for i in idxs:
            r = recs[i]
            if r["obj"] and r["action"] != "del":
                anchor = i
        if anchor is None:
            for i in idxs:
                r = recs[i]
                if r["c"][3] == key[1] and r["action"] != "del":
                    anchor = i
        if anchor is None:
            raise AssertionError("B 无该客体锚行（插入位置需人工定）: %s 键=%r" % (p, key))
        ar = recs[anchor]
        ev_new = key[0] if key[0] is not None else "-"
        tmpl_line = slot_replace(lines[anchor], ar["action"]) if ar["action"] else lines[anchor]
        newline = slot_replace(tmpl_line, ["殴打", SEP.join(segs_new), ev_new, key[1]])
        inserts.setdefault(anchor, []).append(newline)
        placed.add(key)
    out = []
    changed = 0
    for i, line in enumerate(lines):
        r = recs.get(i)
        if r is not None and r["action"] is not None:
            if r["action"] == "del":
                changed += 1
                continue
            nl = slot_replace(line, r["action"])
            if nl != line:
                changed += 1
            out.append(nl)
        else:
            out.append(line)
        if i in inserts:
            for nl in inserts[i]:
                out.append(nl)
                changed += 1
    return out, changed


def b_plan(b):
    desired = b_desired(b)
    res = OrderedDict()
    for p in sorted(discover_bfiles().values()):
        bom, L = read(p)
        has_mine = any(cells(l) and cells(l)[0] == "殴打" and len(cells(l)) == 4 and
                       any(b_is_mine(b, s) for s in cells(l)[1].split(SEP)) for l in L)
        g = desired.get(p, OrderedDict())
        if not has_mine and not g:
            continue
        newL, ch = b_reconcile_file(b, p, L, g)
        if newL != L:
            res[p] = (bom, newL, ch)
    return res


# ---------- C 5-尊卑相犯 ----------
def discover_c_blocks():
    blocks = []
    for dirpath, _d, files in os.walk(full(CTAB)):
        for fn in sorted(files):
            if not fn.endswith(".xml"):
                continue
            p = os.path.relpath(os.path.join(dirpath, fn), ROOT).replace(os.sep, "/")
            bom, L = read(p)
            words = re.findall(r'<word value="([^"]+)"', "\n".join(L))
            cur_h2 = ""
            for i, l in enumerate(L):
                ls = l.lstrip("\ufeff")
                if ls.startswith("<h2>"):
                    cur_h2 = ls[4:ls.rindex("</h2>")] if "</h2>" in ls else ls[4:]
                if ls.startswith("<x-table"):
                    try:
                        j = next(k for k in range(i + 1, len(L)) if L[k] == "</x-table>")
                    except StopIteration:
                        continue
                    hdr = cells(L[i + 1]) if i + 1 < j else []
                    agg = [k for k in range(i + 2, j)
                           if cells(L[k]) and cells(L[k])[0] == "殴打"]
                    if agg:
                        mt = re.search(r'title="([^"]*)"', ls)
                        blocks.append({"p": p, "bom": bom, "h2": cur_h2,
                                       "title": mt.group(1) if mt else "",
                                       "hdr": hdr, "agg": agg, "L": L, "words": words})
    return blocks


def norm_obj(s):
    return re.sub(r"（[^（）]*）", "", s)


def c_locate(b, blocks, override=None):
    exp_labels = [("*" if (len(b.ft) == 1 and b.ft[0][0] == "未伤") else lab)
                  for lab, _, _, _ in b.ft]
    cands = []
    for blk in blocks:
        if override and blk["p"] != override:
            continue
        if blk["hdr"] not in (["罪行", "*", "法定刑", "十恶", "法条"],
                              ["罪行", "*", "法定刑", "法条"]):
            continue
        blabels = [cells(blk["L"][k])[1] for k in blk["agg"]]
        sc = 6 * sum((Counter(blabels) & Counter(exp_labels)).values())
        if Counter(blabels) == Counter(exp_labels):
            sc += 40
        base = blk["p"].rsplit("/", 1)[-1][:-4]
        base2 = re.sub(r"^\d+-", "", base)
        subj, obj = b.subject, b.object
        if obj in blk["words"]:
            sc += 30
        if subj and blk["h2"] == subj + "犯" + obj:
            sc += 60
        elif blk["h2"] and blk["h2"].endswith("犯" + obj) and subj and subj in blk["h2"]:
            sc += 30
        elif blk["h2"] and obj in blk["h2"]:
            sc += 5
        t = blk["title"]
        if subj and t.startswith(subj + "对"):
            sc += 40
        if ("对" + obj) in t:
            sc += 20
        elif subj and obj in t:
            sc += 0
        if subj and subj in t:
            sc += 5
        if subj:
            pat = "（%s犯）%s" % (subj, obj)
            if base2 == pat:
                sc += 60
            elif base2.startswith(pat):
                sc += 40
        if base2 == obj:
            sc += 50
        elif base2.startswith(obj + "、"):
            sc += 40
        elif norm_obj(base2) == obj:
            sc += 40
        elif obj in base2:
            sc += 8
        if subj and subj in base2:
            sc += 5
        if obj in blk["p"]:
            sc += 2
        if subj and subj in blk["p"]:
            sc += 2
        cands.append((sc, blk))
    if not cands:
        raise AssertionError("C 无候选殴打块" + ("（--cfile=%s）" % override if override else ""))
    cands.sort(key=lambda x: -x[0])
    top = cands[0]
    if len(cands) > 1 and cands[1][0] == top[0]:
        raise AssertionError("C 候选不唯一: " + "；".join(
            "%s[%s]=%d" % (x[1]["p"], x[1]["h2"], x[0]) for x in cands[:4]))
    if top[0] < 20:
        raise AssertionError("C 候选匹配度过低: %s score=%d" % (top[1]["p"], top[0]))
    return top[1]


def row_eq(o, d):
    return len(o) == len(d) and all(dd is None or oo == dd for oo, dd in zip(o, d))


def make_new_rows(L, idxs, desired):
    old_rows = [cells(L[i]) for i in idxs]
    old_by_label = {}
    for k, r in enumerate(old_rows):
        old_by_label.setdefault(r[1], k)
    out = []
    if len(idxs) == len(desired):
        for k, d in enumerate(desired):
            if old_rows[k][1] == d[1]:
                j = k
            elif d[1] in old_by_label:
                j = old_by_label[d[1]]
            else:
                j = k
            o = old_rows[j]
            vals = [o[t] if d[t] is None else d[t] for t in range(len(o))]
            out.append(slot_replace(L[idxs[j]], vals))
        return out
    tmpl = L[idxs[0]]
    for d in desired:
        vals = []
        for t, v in enumerate(d):
            if v is None:
                k = old_by_label.get(d[1])
                v = old_rows[k][t] if (k is not None and len(old_rows[k]) > t) else "-"
            vals.append(v)
        out.append(slot_replace(tmpl, vals))
    return out


def c_desired(b, has_evil_col):
    single = len(b.ft) == 1 and b.ft[0][0] == "未伤"
    out = []
    for lab, val, ev, art in b.ft:
        if has_evil_col:
            out.append(["殴打", ("*" if single else lab), val, ev if b.has_evil else None, art])
        else:
            assert not b.has_evil, "C 表无十恶列而基准有十恶值: %s %s" % (lab, ev)
            out.append(["殴打", ("*" if single else lab), val, art])
    return out


def c_plan(b, override=None):
    blk = c_locate(b, discover_c_blocks(), override)
    L = blk["L"]
    desired = c_desired(b, blk["hdr"] == ["罪行", "*", "法定刑", "十恶", "法条"])
    old_idx = blk["agg"]
    old_rows = [cells(L[i]) for i in old_idx]
    if len(old_rows) == len(desired) and all(row_eq(o, d) for o, d in zip(old_rows, desired)):
        return OrderedDict(), blk
    new_lines = make_new_rows(L, old_idx, desired)
    oldset = set(old_idx)
    first = old_idx[0]
    out = L[:first] + new_lines + [L[k] for k in range(first, len(L)) if k not in oldset]
    return OrderedDict([(blk["p"], (blk["bom"], out, len(old_idx) + len(new_lines)))]), blk


# ---------- D 3-罪刑表 8-斗讼律/1-殴打.xml ----------
def parse_d_blocks(L):
    blocks = []
    for i, l in enumerate(L):
        if l == "<x-table>":
            j = next(k for k in range(i + 1, len(L)) if L[k] == "</x-table>")
            blocks.append({"start": i, "close": j,
                           "hdr": cells(L[i + 1]) if i + 1 < j else []})
    return blocks


def d_target_cols(b):
    """D 列 1 词形：默认 主体殴客体（裸客体=客体）；历史分词/合体别名见下。"""
    if b.subject == "媵妾":
        return ["媵殴" + b.object + SEP + "妾殴" + b.object]
    if b.object == "媵妾":
        return [b.subject + "殴媵", b.subject + "殴妾"]
    if b.object in ("子之妻", "孙之妻"):
        return ["子孙之妻"]
    if b.object in ("子之妾", "孙之妾"):
        return ["子孙之妾"]
    return [b.d_col1]


def d_hdr_form(hdr):
    """D 块列形：两列形=表头第 2 格为 *（客体|*|情节|刑罚|[十恶]|法条，6+1）；否则单列形。
    返回 (two, evil)。"""
    two = len(hdr) >= 2 and hdr[1] == "*"
    rest = hdr[2:] if two else hdr[1:]
    assert rest in (["情节", "刑罚", "十恶", "法条"], ["情节", "刑罚", "法条"]), "D 表头异常: %r" % (hdr,)
    return two, rest[-2] == "十恶"


def d_desired(b, hdr, key):
    """期望行（按组实际列形 key 输出——含别名形/两列形）：
    单列形 col1=key（组既有 col1，含 历史别名/合体形）；两列形 殴式行 key=(裸客体,主体词形)、
    非殴式行 key=族名 col2=*。"""
    two, evil = d_hdr_form(hdr)
    out = []
    for lab, val, ev, art in b.ft:
        row = []
        if two:
            if b.subject:
                col1, col2 = key
            else:
                col1, col2 = key, "*"
            row += [col1, col2]
        else:
            row.append(key)
        row.append(lab)
        row.append(val)
        if evil:
            row.append(ev if b.has_evil else None)
        row.append(art)
        out.append(row)
    return out


def d_row_match(b, hdr, c):
    """D 行匹配：单列形 col1=族名；两列形 殴式行 (裸客体, 主体词形)、非殴式行 (族名, *)。"""
    if not c:
        return False
    two, _ = d_hdr_form(hdr)
    if two:
        if b.subject:
            return c[0] == b.object and len(c) > 1 and c[1] == b.d_col1
        return c[0] == b.d_col1 and len(c) > 1 and c[1] == "*"
    return c[0] == b.d_col1


def apply_row_groups(L, groups_new):
    out = []
    pos = 0
    for idxs, new_lines in sorted(groups_new, key=lambda g: g[0][0]):
        assert idxs[0] >= pos
        out.extend(L[pos:idxs[0]])
        out.extend(new_lines)
        pos = idxs[-1] + 1
    out.extend(L[pos:])
    return out


def d_plan(b):
    bom, L = read(DTAB)
    blocks = parse_d_blocks(L)
    groups = []  # (blk, key, [row idx])
    for blk in blocks:
        two = d_hdr_form(blk["hdr"])[0]
        bycol = OrderedDict()
        for k in range(blk["start"] + 2, blk["close"]):
            c = cells(L[k])
            if d_row_match(b, blk["hdr"], c):
                key = tuple(c[:2]) if (two and b.subject) else c[0]
                bycol.setdefault(key, []).append(k)
        for key, idxs in bycol.items():
            groups.append((blk, key, idxs))
    if not groups:
        cols = d_target_cols(b)  # 历史分词/合体别名
        for blk in blocks:
            bycol = OrderedDict()
            for k in range(blk["start"] + 2, blk["close"]):
                c = cells(L[k])
                if c and c[0] in cols:
                    bycol.setdefault(c[0], []).append(k)
            for key, idxs in bycol.items():
                groups.append((blk, key, idxs))
        if not groups:
            raise AssertionError("D 无该客体行（客体=%s，别名=%r）: %s" % (b.d_col1, cols, DTAB))
    gnew = []
    for blk, key, idxs in groups:
        assert idxs == list(range(idxs[0], idxs[-1] + 1)), "D 该客体行不连续: %r" % (key,)
        desired = d_desired(b, blk["hdr"], key)
        old_rows = [cells(L[k]) for k in idxs]
        if len(old_rows) == len(desired) and all(row_eq(o, d) for o, d in zip(old_rows, desired)):
            continue
        new_lines = make_new_rows(L, idxs, desired)
        gnew.append((idxs, new_lines))
    if not gnew:
        return OrderedDict()
    out = apply_row_groups(L, gnew)
    return OrderedDict([(DTAB, (bom, out, 1))])


# ---------- E 转置七表 ----------
def e3_col4(b):
    """E 之三 第4列（用刃致伤）期望值：
    首表无 致折伤 档，或 致伤格 != 未伤格（用刃致伤自成有刑档，折伤档由 之二 承载）
      → 矩阵[致伤][用刃]格原值；
    有 致折伤 档且 致伤格 == 未伤格（用刃致伤不分化）
      → 转置表合并既裁复合形：未伤段（无罪标注（未折伤））⏎折伤段（致折伤）（斗殴/故殴 标记随首表）。"""
    v = b.mt[MK["致伤"]][3]
    zhe = {}
    for lab, val, _ev, _art in b.ft:
        m = re.fullmatch(r"(?:（(斗殴|故殴)）)?(?:（用刃）)?致折伤", lab)
        if m:
            assert m.group(1) not in zhe, "首表 致折伤 档重复: " + lab
            zhe[m.group(1)] = val
    if not zhe or v != b.mt[MK["未伤"]][3]:
        return v
    segs = ["无罪（未折伤）" if v == "无罪" else v]
    for k in (None, "斗殴", "故殴"):
        if k in zhe:
            segs.append(zhe[k] + "（致折伤）" + (("（" + k + "）") if k else ""))
    return SEP.join(segs)


def e_desired(b):
    assert b.mt is not None
    out = OrderedDict()
    for name in EF:
        out[name] = [b.mt[MK[key]][j] for key, j in E_COLS[name]]
    out["殴打量刑表之三"][1] = e3_col4(b)
    return out


def e_locate_cols(b):
    if b.subject:
        if b.object == "媵妾":
            return [b.subject + "殴媵", b.subject + "殴妾"]
        return [b.d_col1]
    return None


def e_plan_changes(b):
    if b.mt is None:
        return OrderedDict(), ["E 单表型无下表矩阵 → E SKIP"]
    want = e_desired(b)
    res = OrderedDict()
    notes = []
    cols = e_locate_cols(b)
    for name in EF:
        p = ETAB + "/" + name + ".xml"
        bom, L = read(p)
        hits = []
        wild = None
        for i, l in enumerate(L):
            c = cells(l)
            if len(c) < 2 or c[0] == "客体":
                continue
            if cols is not None:
                if c[1] in cols:
                    hits.append((i, c))
                elif c[0] == b.object and c[1] == "*":
                    wild = (i, c)  # 同客体通配行（多主体同值合并承载）
            else:
                if c[1] == b.object or (c[0] == b.object and c[1] == "*"):
                    hits.append((i, c))
        if not hits:
            if wild is not None:
                if wild[1][2:] == want[name]:
                    continue  # 通配行值与本族一致 → 已承载，不插行
                notes.append("E %s 通配行值与本族期望不符 → SKIP（需人工裁）" % name)
                continue
            # 缺行 → 插在 col0==客体 的组末行后（无锚行则 SKIP）
            anchor = None
            for i, l in enumerate(L):
                c = cells(l)
                if not c or c[0] == "客体":
                    continue
                if c[0] == b.object:
                    anchor = i
            if anchor is None:
                notes.append("E %s 无该客体行且无锚行 → SKIP（插入位置需人工定）" % name)
                continue
            newrow = TAB.join([b.object, b.e_col2] + want[name])
            newL = L[:anchor + 1] + [newrow] + L[anchor + 1:]
            res[p] = (bom, newL, 1)
            continue
        exp_n = len(cols) if cols is not None else 1
        assert len(hits) == exp_n, "E %s 该客体行数应为 %d（找到 %d）" % (name, exp_n, len(hits))
        repl = {}
        for i, c in hits:
            vals = c[2:]
            if vals == want[name]:
                continue
            assert len(vals) == len(want[name]), "E %s 列数不符: %d vs %d" % (
                name, len(vals), len(want[name]))
            repl[i] = slot_replace(L[i], c[:2] + want[name])
        if not repl:
            continue
        newL = [repl.get(i, l) for i, l in enumerate(L)]
        res[p] = (bom, newL, len(repl))
    return res, notes


# ---------- 汇总 ----------
def load_all(b, override=None):
    changes = OrderedDict()
    notes = []
    try:
        changes.update(b_plan(b))
    except AssertionError as e:
        notes.append("B FAIL: " + str(e))
    try:
        cp, bt = c_plan(b, override)
        changes.update(cp)
    except AssertionError as e:
        notes.append("C FAIL: " + str(e))
    try:
        changes.update(d_plan(b))
    except AssertionError as e:
        notes.append("D FAIL: " + str(e))
    try:
        ep, en = e_plan_changes(b)
        changes.update(ep)
        notes += en
    except AssertionError as e:
        notes.append("E FAIL: " + str(e))
    return changes, notes


def describe_change(p, old_lines, new_lines):
    oldset = Counter(old_lines)
    newset = Counter(new_lines)
    added = newset - oldset
    removed = oldset - newset
    print("  %s：-%d 行/ +%d 行" % (p, sum(removed.values()), sum(added.values())))
    for l in list(removed)[:3]:
        if l.strip():
            print("    - " + show(l)[:140])
    for l in list(added)[:3]:
        if l.strip():
            print("    + " + show(l)[:140])


def plan_cmd(b, override=None):
    changes, notes = load_all(b, override)
    print("基准 %s：主体=%s 客体=%s；首表 %d 行%s；矩阵 %s" % (
        b.rel, b.subject or "（无）", b.object, len(b.ft),
        "（含十恶列）" if b.has_evil else "",
        "13 行" if b.mt is not None else "无（单表型）"))
    for n in notes:
        print("SKIP/FAIL:", n)
    if not changes:
        print("PLAN：四处投影已与基准一致，无改动")
    else:
        for p, (bom, newL, ch) in changes.items():
            bom0, oldL = read(p)
            describe_change(p, oldL, newL)
    fails = [n for n in notes if "FAIL" in n]
    return 1 if fails else 0


_WRITTEN = set()  # 本次命令运行内已写路径（多客体顺序 apply 时，对本运行自身写入豁免 clean 断言）


def apply_cmd(b, override=None):
    changes, notes = load_all(b, override)
    for n in notes:
        print("SKIP/FAIL:", n)
    fails = [n for n in notes if "FAIL" in n]
    if fails:
        print("FAIL：存在无法定位/不唯一的层，未写入任何文件")
        return 1
    for p in changes:
        if p not in _WRITTEN:
            st = git_status(p)
            assert st == b"", "目标文件有未提交改动，先提交或还原: " + p
    for p, (bom, newL, ch) in changes.items():
        write(p, bom, newL)
        _WRITTEN.add(p)
        print("WROTE", p)
    if not changes:
        print("APPLY：无改动")
    return 0


def verify_cmd(b, override=None):
    changes, notes = load_all(b, override)
    for n in notes:
        print("SKIP/FAIL:", n)
    fails = [n for n in notes if "FAIL" in n]
    if changes:
        for p in changes:
            print("DIFF", p)
        print("VERIFY FAIL：投影与基准不一致（先 apply）")
        return 1
    if fails:
        print("VERIFY FAIL：存在无法定位/不唯一的层")
        return 1
    print("VERIFY OK：基准 %d 行 ↔ B/C/D/E 四处投影一致（全量同步零差异）" % len(b.ft))
    return 0


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else ""
    rel = None
    override = None
    k = 1
    while k < len(args):
        if args[k] == "--cfile":
            override = args[k + 1].replace("\\", "/")
            k += 2
        elif args[k] == "--pad-width":
            k += 2  # 兼容旧参；全量同步以原行骨架为宽度基准，不再需要
        else:
            assert rel is None, "多余参数: " + args[k]
            rel = args[k]
            k += 1
    if cmd not in ("plan", "apply", "verify") or rel is None:
        print(__doc__)
        raise SystemExit(2)
    objs = MULTI_OBJ.get(inner_name(rel)[1], [None])
    rcs = []
    for o in objs:
        b = Baseline(rel, obj=o)
        if len(objs) > 1:
            print("── 多客体合并基准 · 客体=%s ──" % b.object)
        if cmd == "plan":
            rcs.append(plan_cmd(b, override))
        elif cmd == "apply":
            rcs.append(apply_cmd(b, override))
        else:
            rcs.append(verify_cmd(b, override))
    raise SystemExit(max(rcs))


if __name__ == "__main__":
    try:
        main()
    except AssertionError as e:
        print("FAIL:", e)
        raise SystemExit(1)
