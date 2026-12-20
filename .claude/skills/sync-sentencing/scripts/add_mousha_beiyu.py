#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
add_mousha_beiyu.py —— 谋杀卑幼新客体一键落地（可复用脚本）
（2026-12-20 用户令：后续新增谋杀卑幼客体仅执行本脚本，脚本出错才介入修复）

用法（仓库根执行）:
  python .claude/skills/sync-sentencing/scripts/add_mousha_beiyu.py <客体> [--dry]
  --dry 只推导与预览，不写盘、不提交、不跑同步。

每客体自动完成（各步独立幂等，中断后重跑自动收敛）：
  1. 锚点：殴杀量刑表 该客体行（须恰一行；多主体行如 子 → FAIL）取
     非刃故杀/刃故杀（列值取「（故殴）」段或单值，去「皆」）；刃差（两值不等）→ FAIL
     （256-谋杀「（用刃）」列形 与 刃差谋杀量刑表形 待用户裁定，如 孙/子）。
  2. 谋杀量刑表（X）.xml 新建（src/释义/量刑表/谋杀/，代表名；主犯=谋杀三档；
     预谋/致伤：从犯（重要作用）=−1、（次要作用）同值不另减、（没有实施）=−2；
     致死：−1/−2/−3。UTF-8 无 BOM、CRLF、无尾换行，循兄弟之子模板）。
  3. 256-谋杀.xml 上表+1行、下表+预谋/致伤/致死 3行（预谋=故杀−2/致伤=−1/致死=故杀；
     十恶均不睦；法条 253.1）。
  4. 264.1-厌魅.xml / 264.2-诅咒.xml 上矩阵+1行（末列 ×）、下明细+6行
     （意图杀人=谋杀预谋−2、意图杀人致伤=谋杀致伤−2、意图致人疾苦=再−2、
     意图致人疾苦致伤=再−2、两致死档=谋杀死刑档不减等；十恶：厌魅 意图杀人三档
     不道\\n不睦、诅咒 不睦、疾苦一律 -；法条 264）。
  5. 插入位＝config/客体优先级.txt 序（完美匹配→最长前缀匹配；未收录 FAIL）。
  6. C 侧 5-尊卑相犯 落 目录 -.xml（用户裁「尊卑应插入到 兄弟之子（女） 中」＋
     通则「未明确说明时男女同处理，子 表示 子女」；映射见 CMAP，未收录 FAIL）：
     播种 谋杀3行＋厌魅6行＋诅咒6行——5 列头表插于首个后继罪行块（殴打等）前；
     4 列旧形（无十恶列）→ 文件首表前插独立 x-table（自带 5 列头，循 92ebacc 形）。
  7. B 侧 4-量刑表 刑罚文件无同族罪块时播种（谋杀锚 厌魅块前、厌魅锚 诅咒块前、
     诅咒锚 厌魅块后；无锚可依 → FAIL 人工定位，落过一次后由同步脚本接管）。
  8. 分笔提交（基准+量刑表 / 种子+CFILES 登记 / 同步落盘，只 add 本次涉及路径），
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
MOU_STAGES = ["预谋", "致伤", "致死"]
LATER_BLOCKS = {"殴打", "过失杀伤", "詈骂", "告言", "诬告", "诈称",
                "闻丧", "居丧", "供养有缺", "违犯教令"}

# C 落点映射：代表名 -> (5-尊卑相犯 相对路径, 完整类推名)。用户裁：落目录 -.xml、
# 未明确说明时男女同处理（子 表示 子女）。未收录客体 → FAIL 待登记。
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


def pen(s):
    return s[1:] if s.startswith("皆") else s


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


def cindex(cl, k):
    if k in cl:
        return cl.index(k)
    best = None
    for i, p in enumerate(cl):
        if k.startswith(p) and (best is None or len(p) > len(cl[best])):
            best = i
    if best is None:
        fail("客体不在 config/客体优先级.txt（无完美/前缀匹配）: " + k)
    return best


def insert_rel(rows, ke, cl):
    """rows=某表数据行；返回新客体行应插入的相对行号（0=紧随表头）。
    锚=config 序位在新客体之前、且序位最大的既有客体；无则置顶。"""
    groups = OrderedDict()
    for i, l in enumerate(rows):
        cs = cells(l)
        if not cs:
            continue
        g = groups.setdefault(cs[0], [i, i])
        g[1] = i
    ki = cindex(cl, ke)
    best = None
    for k, (a, b) in groups.items():
        ik = cindex(cl, k)
        if ik >= ki:
            continue
        if best is None or ik > best[0]:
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


# ---------- 派生 ----------
def derive(ke):
    L = read(OU_SHA)
    bl = blocks(L)
    assert len(bl) == 1, "殴杀量刑表应单表"
    a, b = bl[0]
    rows = [cells(l) for l in L[a + 2:b] if cells(l)]
    hits = [r for r in rows if r[0] == ke]
    if not hits:
        fail("殴杀量刑表无该客体行（基准缺位，须用户提供）: " + ke)
    if len(hits) > 1:
        fail("殴杀量刑表该客体有多行（多主体锚点歧义，须用户裁定取哪行）: %s ×%d" % (ke, len(hits)))
    r = hits[0]
    assert len(r) == 4, "殴杀量刑表行列数异常: " + str(r)
    fw = pen(gu_sha(r[2]))
    ry = pen(gu_sha(r[3]))
    if fw != ry:
        fail("%s 存在刃差（非刃故杀=%s，用刃故杀=%s）。按规则须拆双链，但两处表形待用户裁定：\n"
             "  ① 256-谋杀 上表「（用刃）」三列列形（分块置尾 / 逐档并置）\n"
             "  ② 谋杀量刑表（%s）刃差表形（现模板仅无刃差形）\n"
             "裁定后扩展本脚本再执行。" % (ke, fw, ry, ke))
    zhi_si = fw
    zhi_shang = step_down(zhi_si, 1)
    yu_mou = step_down(zhi_si, 2)
    k_sha = step_down(yu_mou, 2)      # 意图杀人 = 谋杀预谋 −2
    k_shang = step_down(zhi_shang, 2)  # 意图杀人致伤 = 谋杀致伤 −2
    kb_sha = step_down(k_sha, 2)       # 意图致人疾苦 = 再 −2
    kb_shang = step_down(k_shang, 2)   # 意图致人疾苦致伤 = 再 −2
    print("锚点 %s：非刃故杀=%s（用刃故杀=%s 同值，无刃差）" % (ke, fw, ry))
    for name, v in (("谋杀预谋", yu_mou), ("谋杀致伤", zhi_shang), ("谋杀死刑", zhi_si),
                    ("厌魅/诅咒 意图杀人", k_sha), ("意图杀人致伤", k_shang), ("意图杀人致死", zhi_si),
                    ("意图致人疾苦", kb_sha), ("意图致人疾苦致伤", kb_shang), ("意图致人疾苦致死", zhi_si)):
        print("  %-18s %s" % (name, v))
    return yu_mou, zhi_shang, zhi_si, k_sha, k_shang, kb_sha, kb_shang


def lx_file_lines(yu, shang, si):
    return [
        "<x-table>",
        "-\t主犯\t从犯\\n（重要作用）\t从犯\\n（次要作用）\t从犯\\n（没有实施）",
        "预谋\t%s\t%s\t%s\t%s" % (yu, step_down(yu, 1), step_down(yu, 1), step_down(yu, 2)),
        "致伤\t%s\t%s\t%s\t%s" % (shang, step_down(shang, 1), step_down(shang, 1), step_down(shang, 2)),
        "致死\t%s\t%s\t%s\t%s" % (si, step_down(si, 1), step_down(si, 2), step_down(si, 3)),
        "</x-table>",
    ]


def main():
    args = [a for a in sys.argv[1:]]
    dry = "--dry" in args
    args = [a for a in args if a != "--dry"]
    if len(args) != 1 or not args[0]:
        print(__doc__)
        raise SystemExit(2)
    ke = args[0]
    cl = config_list()
    cindex(cl, ke)  # 序位检查前置
    if ke not in CMAP:
        fail("客体不在本脚本 CMAP（5-尊卑相犯 落点未登记）: " + ke)
    c_rel, c_full = CMAP[ke]
    c_path = os.path.join(CTAB, c_rel)
    if not os.path.exists(full(c_path)):
        fail("C 落点文件不存在（新建须用户显式授权）: " + c_path)

    yu, shang, si, k_sha, k_shang, kb_sha, kb_shang = derive(ke)
    lx_path = "%s/谋杀量刑表（%s）.xml" % (LX_DIR, ke)
    lx_exists = os.path.exists(full(lx_path))

    # ---- 值行（无条件构造；new 用于写基准，播种复用） ----
    up_vals = [ke, yu, shang, si]
    dn_vals = [[ke, q, v, "不睦", "253.1"] for q, v in zip(MOU_STAGES, [yu, shang, si])]
    mx_vals_ym = [ke, k_sha, k_shang, si, kb_sha, kb_shang, si, "×"]
    mx_vals_zz = list(mx_vals_ym)
    dt_vals_ym = [[ke, "意图杀人", k_sha, "不道\\n不睦", "264"],
                  [ke, "意图杀人致伤", k_shang, "不道\\n不睦", "264"],
                  [ke, "意图杀人致死", si, "不道\\n不睦", "264"],
                  [ke, "意图致人疾苦", kb_sha, "-", "264"],
                  [ke, "意图致人疾苦致伤", kb_shang, "-", "264"],
                  [ke, "意图致人疾苦致死", si, "-", "264"]]
    dt_vals_zz = [[ke, "意图杀人", k_sha, "不睦", "264"],
                  [ke, "意图杀人致伤", k_shang, "不睦", "264"],
                  [ke, "意图杀人致死", si, "不睦", "264"],
                  [ke, "意图致人疾苦", kb_sha, "-", "264"],
                  [ke, "意图致人疾苦致伤", kb_shang, "-", "264"],
                  [ke, "意图致人疾苦致死", si, "-", "264"]]

    # ---- 基准编辑计划 ----
    edits = []
    L = read(MOUSHA)
    bl = blocks(L)
    assert len(bl) == 2, "256-谋杀 应双表"
    (ua, ub), (da, db) = bl
    assert cells(L[ua + 1]) == ["客体", "预谋", "致伤", "致死"], "谋杀上表表头异形"
    assert cells(L[da + 1]) == HDR5, "谋杀下表表头异形"
    up_rows = [l for l in L[ua + 2:ub] if cells(l)]
    dn_rows = [l for l in L[da + 2:db] if cells(l)]
    new_mode = all(cells(l)[0] != ke for l in dn_rows)
    if not new_mode:
        print("已落地（256-谋杀 下表已有 %s），进入收敛模式：仅补种子与同步" % ke)
    if new_mode:
        at_u = ua + 2 + insert_rel(up_rows, ke, cl)
        at_d = da + 2 + insert_rel(dn_rows, ke, cl)
        tg_u = col_targets(up_rows, 4)
        tg_d = col_targets(dn_rows, 5)
        edits.append((MOUSHA, [(at_u, [flow_mkline(up_vals, tg_u)]),
                               (at_d, [flow_mkline(v, tg_d) for v in dn_vals])]))
    for p in (YANMEI, ZUZHOU):
        L = read(p)
        bl = blocks(L)
        assert len(bl) == 2, p + " 应双表"
        (ma, mb), (ta, tb) = bl
        mh = cells(L[ma + 1])
        assert mh[0] == "客体" and len(mh) == 8 and mh[7] == "为求爱媚", p + " 矩阵表头异形"
        assert cells(L[ta + 1]) == HDR5, p + " 明细表头异形"
        mx_rows = [l for l in L[ma + 2:mb] if cells(l)]
        dt_rows = [l for l in L[ta + 2:tb] if cells(l)]
        if new_mode:
            at_m = ma + 2 + insert_rel(mx_rows, ke, cl)
            at_t = ta + 2 + insert_rel(dt_rows, ke, cl)
            vals = mx_vals_ym if p == YANMEI else mx_vals_zz
            dts = dt_vals_ym if p == YANMEI else dt_vals_zz
            edits.append((p, [(at_m, [flow_mkline(vals, col_targets(mx_rows, 8))]),
                              (at_t, [flow_mkline(v, col_targets(dt_rows, 5)) for v in dts])]))

    if dry:
        print("---- dry 预览（不写盘不提交不同步） ----")
        for p, ins in edits:
            print("[编辑]", p)
            for at, rws in ins:
                print("  @行%d" % at)
                for r in rws:
                    print("   +", show(r))
        if new_mode and not lx_exists:
            print("[新建]", lx_path)
            for l in lx_file_lines(yu, shang, si):
                print("   ", show(l))
        print("[C 播种]", c_path, "（谋杀3+厌魅6+诅咒6 行）")
        print("[CFILES 登记] sync_mousha.py / sync_yanmei.py ←", c_rel)
        bm = bfile_map()
        seed_specs = []
        for zui, stages in (("谋杀", [(q, v) for q, v in zip(MOU_STAGES, [yu, shang, si])]),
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
            has = any(cells(l) and cells(l)[0] == zui for l in L)
            az = {"谋杀": "厌魅", "厌魅": "诅咒", "诅咒": "厌魅"}[zui]
            anch = any(cells(l) and cells(l)[0] == az for l in L)
            if has:
                continue
            print("[B 播种将执行] %s @ %s（锚 %s 块%s）段=%s"
                  % (zui, bp, az, "有" if anch else "缺失→将FAIL", "/".join(qs)))
        print("dry 完成")
        return

    # 1) 基准 + 谋杀量刑表
    c1_paths = []
    if new_mode:
        for p, ins in edits:
            write(p, splice(read(p), ins))
            c1_paths.append(p)
    if not lx_exists:
        write(lx_path, lx_file_lines(yu, shang, si))
        c1_paths.append(lx_path)
        print("新建", lx_path)
    commit_if("谋杀/厌魅/诅咒 基准补充客体 %s%s：锚点 殴杀量刑表 故杀 %s（无刃差）；"
              "谋杀 预谋%s/致伤%s/致死%s（预谋−2/致伤−1/致死=故杀去皆，十恶均不睦，法条 253.1）；"
              "厌魅/诅咒 意图杀人%s/杀人致伤%s/杀人致死%s/疾苦%s/疾苦致伤%s/疾苦致死%s"
              "（意图杀人=谋杀−2、致伤=谋杀致伤−2、疾苦再−2、致死档不减等；为求爱媚 ×；"
              "意图杀人十恶 厌魅 不道\\n不睦/诅咒 不睦、疾苦 -）；插入位按 config/客体优先级；"
              "谋杀量刑表（%s）按模板新建（从犯 预谋致伤 −1/−2 次要同值、致死 −1/−2/−3）；docs/ 不代入"
              % (ke, "" if new_mode else "（收敛重跑，基准已落地）", si, yu, shang, si,
                 k_sha, k_shang, si, kb_sha, kb_shang, si, ke),
              c1_paths)

    # 2) C 播种 + CFILES 登记 + B 播种
    seed_paths = []
    L = read(c_path)
    if not any(cells(l) and cells(l)[0] == "谋杀" for l in L):
        a0, b0 = blocks(L)[0]
        hdr = cells(L[a0 + 1])
        n = len(hdr)
        if n == 5:
            data = list(range(a0 + 2, b0))
            data_rows = [L[i] for i in data if cells(L[i])]
            later = [i for i in data if cells(L[i]) and cells(L[i])[0] in LATER_BLOCKS]
            assert later, "C 5列表无后继罪行块可定位: " + c_path
            tg = col_targets(data_rows, 5)
            rows = ([flow_mkline(v, tg) for v in dn_vals] + [""]
                    + [flow_mkline(v, tg) for v in dt_vals_ym] + [""]
                    + [flow_mkline(v, tg) for v in dt_vals_zz] + [""])
            write(c_path, splice(L, [(later[0], rows)]))
            seed_paths.append(c_path)
            print("C 播种（5列表内插于后继块前）", c_path)
        elif n == 4:
            blk = (['<x-table title="尊长对%s的犯罪">' % c_full,
                    "罪行\t*\t法定刑\t十恶\t法条"]
                   + [TAB.join(v) for v in dn_vals] + [""]
                   + [TAB.join(v) for v in dt_vals_ym] + [""]
                   + [TAB.join(v) for v in dt_vals_zz]
                   + ["</x-table>", ""])
            write(c_path, splice(L, [(a0, blk)]))
            seed_paths.append(c_path)
            print("C 播种（4列旧形→文件首表前独立块）", c_path)
        else:
            fail("C 文件首表表头 %d 列，形态不明: %s" % (n, c_path))
    else:
        print("C 已播种，跳过", c_path)

    for script in ("sync_mousha.py", "sync_yanmei.py"):
        sp = os.path.join(SYNC_DIR, script)
        t = open(full(sp), encoding="utf-8", newline="").read()
        entry = '    ("%s", ["%s"]),' % (c_rel, ke)
        if entry in t:
            print("CFILES 已登记，跳过", script)
            continue
        m = re.search(r"CFILES = OrderedDict\(\[(.*?)\n\]\)", t, re.S)
        assert m, "CFILES 块定位失败: " + script
        t2 = t[:m.end(1)] + CRLF + entry + t[m.end(1):]
        open(full(sp), "w", encoding="utf-8", newline="").write(t2)
        seed_paths.append(sp)
        print("CFILES 登记", script)

    bm = bfile_map()
    seed_specs = []
    for zui, stages in (("谋杀", [(q, v, "不睦", "253.1") for q, v in zip(MOU_STAGES, [yu, shang, si])]),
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
            rows.setdefault((e, f), []).append("%s（%s）" % (ke, q))
        newrows = [TAB.join([zui, SEP.join(segs), e, f]) for (e, f), segs in rows.items()]
        az, pos = {"谋杀": ("厌魅", "before"), "厌魅": ("诅咒", "before"),
                   "诅咒": ("厌魅", "after")}[zui]
        idxs = [i for i, l in enumerate(L) if cells(l) and cells(l)[0] == az]
        assert idxs, "B %s 无 %s 块可锚（插入位置需人工定）: %s" % (p_, az, bp)
        at = idxs[0] if pos == "before" else idxs[-1] + 1
        ins = (newrows + [""]) if pos == "before" else ([""] + newrows)
        write(bp, splice(L, [(at, ins)]))
        b_touched[bp] = 1
        print("B 播种 [%s %s]" % (zui, p_), bp)
    commit_if("%s 种子落格＋CFILES 登记：C 侧 %s 播种 谋杀3+厌魅6+诅咒6 行（目录 -.xml 完整名 %s）；"
              "B 侧无同族罪块刑罚文件按需播种；sync_mousha.py/sync_yanmei.py CFILES 登记 %s"
              % (ke, c_rel, c_full, ke),
              seed_paths + list(b_touched))

    # 3) 同步（plan → apply → verify ×2）
    out_m = run_sync("sync_mousha.py", ["plan"])
    out_m += run_sync("sync_mousha.py", ["apply"])
    run_sync("sync_mousha.py", ["verify"])
    out_y = run_sync("sync_yanmei.py", ["plan"])
    out_y += run_sync("sync_yanmei.py", ["apply"])
    run_sync("sync_yanmei.py", ["verify"])

    changed = set()
    for out in (out_m, out_y):
        for line in out.splitlines():
            if "无改动" in line or "SKIP" in line or "→" not in line:
                continue
            m = re.search(r"(src/.+\.xml)$", line.strip())
            if m:
                changed.add(m.group(1))
    commit_if("%s 同步落盘（add_mousha_beiyu 编排 sync_mousha/sync_yanmei plan→apply→verify 全过）："
              "B/C 投影按基准全量重算补 %s 行，其余客体零改动（verify 断言非目标行==HEAD）" % (ke, ke),
              sorted(changed))
    print("==== %s 一键落地完成 ====" % ke)


if __name__ == "__main__":
    main()
