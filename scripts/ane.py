"""麻醉學考古：直接讀 B11 共筆的 PDF（題目 + 詳解）→ 題目。

PDF 的題號「1.」與選項字母「(A)」是小圖片，不在文字層，所以用版面位置切題：
- 題號圖 x≈85、高≈9；選項字母圖 x≈106、寬≥15；組合題的敘述編號圖 x≈106、寬<14.5；§ 小節圖 x≈63
- 文字行和左邊的標記圖同一高度 → 新的一題／選項／敘述；否則接在上一個後面
答案：詳解表（題號｜答案｜詳解三欄）為主，每段開頭的簡答表交叉比對，不一致就報錯。
題號：B10–B03 每卷依小節（單選／多選／問答）各自編號，B07、B06 整卷連號；各老師舊題每位老師從 1 編。
缺題（題幹只有「缺」）略過；選項一半以上是「缺」或沒有答案 → 翻面問答（字卡）；問答題 → 字卡。
圖片：題目附圖、詳解附圖都裁成 PNG（回傳 {名稱: 路徑}），由 build.py 逐張加密。

放射線學的 B11 共筆考古是同一種版面：parse(..., cfg=RAD) 只收最後的「各老師舊題」（B 卷已經手工收在 題庫/考古/）。
"""
import re, tempfile, pathlib, unicodedata

PAPERS = ["B10", "B09", "B08", "B07", "B06", "B05", "B04", "B03"]
CONTINUOUS = {"B07", "B06"}          # 詳解整卷連號（題目卷分小節，但題號接續）
SEC_WORDS = [("問答", "問答"), ("簡答", "問答"), ("多選", "多選"), ("複選", "多選"), ("單選", "單選"), ("是非", "是非"),
             ("選擇", "單選")]   # 放射原卷老師舊題的小節叫「選擇題」
MISSING = {"缺", "（缺）", "(缺)", "（缺)", "(缺）"}
DPI = 150
# 每科的設定：科目、題號／圖檔前綴；teacher_only → 只收各老師舊題（題庫另放 bank「舊考古」）
ANE = {"subject": "麻醉", "id": "ANE", "img": "ane", "teacher_only": False, "bank": "考古"}
RAD = {"subject": "放射線學上", "id": "RADO", "img": "rado", "teacher_only": True, "bank": "舊考古",
       "names": ("王郁棻",)}   # 放射原卷「王郁棻 / CNS Infection & Inflammation」標題沒寫「老師」
NAMES = ()
IMG = "ane"
PRETTY = {}   # (老師, 去空白的標題) → 原本有空白的標題（英文標題顯示用）


def nfkc(s):
    return unicodedata.normalize("NFKC", s or "").strip()


def lines_of(page):
    out = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            spans = [s for s in l["spans"] if s["text"].strip()]
            if not spans:
                continue
            t = "".join(s["text"] for s in l["spans"]).strip()
            x0, y0, x1, y1 = l["bbox"]
            out.append({"x": x0, "x1": x1, "y": y0, "y1": y1, "t": t, "spans": spans})
    return out


def is_pageno(l, page):
    return re.fullmatch(r"\d{1,3}", l["t"]) and 250 < l["x"] < 340 and (l["y"] > page.rect.height - 70 or l["y"] < 50)


def sec_of(t):
    for w, s in SEC_WORDS:
        if w in t:
            return s
    return None


def teacher_title(t):
    m = re.fullmatch(r"(\S+老師|" + "|".join(NAMES or ("老師",)) + r")\s*/\s*(.+)", t.strip())
    if not m:
        return None
    key = (m.group(1), re.sub(r"\s+", "", m.group(2)))
    PRETTY.setdefault(key, re.sub(r"\s+", " ", m.group(2)).strip())
    return key


def crop(page, rect, path):
    r = rect & page.rect
    if r.is_empty or r.width < 20 or r.height < 12:
        return False
    page.get_pixmap(clip=r, dpi=DPI).save(path)
    return True


# ---------------------------------------------------------------- 題目 PDF
def parse_questions(doc, tmp, imgs):
    """→ [{paper, sec, teacher, stem, stmts, opts, figs, page}]（依卷內順序）"""
    import fitz
    qs, cur, item = [], None, None
    paper = sec = teacher = None
    for pi in range(3, len(doc)):
        page = doc[pi]
        lines = [l for l in lines_of(page) if not is_pageno(l, page)]
        marks, figs = [], []
        for im in page.get_image_info():
            x0, y0, x1, y1 = im["bbox"]
            w, h = x1 - x0, y1 - y0
            if 58 <= x0 < 72 and h < 14:
                k = "SEC"
            elif 78 <= x0 < 95 and h < 11:
                k = "NUM"
            elif 100 <= x0 < 112 and h < 14:
                k = "STM" if w < 14.5 else "OPT"
            else:
                figs.append(fitz.Rect(im["bbox"]))
                continue
            marks.append({"k": k, "x": x0, "y": y0})
        vis = []
        for f in figs:      # 圖片多半有遮罩，可見範圍是 bbox 和上下文字之間的空白帶
            top = max([l["y1"] for l in lines if f.y0 - 1 < l["y1"] < (f.y0 + f.y1) / 2] + [f.y0, 0])
            bot = min([l["y"] for l in lines if top + 5 <= l["y"] < f.y1] + [f.y1, page.rect.height])
            vis.append(fitz.Rect(70, top + 1, 540, bot - 1))
        ev = [("L", l["y"], l) for l in lines] + [("F", v.y0, v) for v in vis]
        ev.sort(key=lambda e: e[1])
        used = set()
        for kind, y, obj in ev:
            if kind == "F":
                if cur is None:
                    continue
                name = f"{IMG}-q-p{pi + 1}-{int(obj.y0)}"
                path = pathlib.Path(tmp) / f"{name}.png"
                if crop(page, obj, str(path)):
                    imgs[name] = path
                    cur["figs"].append(name)
                continue
            l, t = obj, obj["t"]
            if re.fullmatch(r"B\d\d ?題目", t):
                paper, sec, teacher, cur, item = t[:3], None, None, None, None
                continue
            tt = teacher_title(t) if l["x"] > 100 else None
            if tt:
                paper, sec, teacher, cur, item = "T", "單選", tt, None, None
                continue
            if re.fullmatch(r"\S{2,4}老師", t) and paper in PAPERS:
                teacher, cur, item = (t, ""), None, None
                continue
            mk = None
            for i, m in enumerate(marks):
                if i not in used and abs(m["y"] - l["y"]) < 5 and m["x"] < l["x"]:
                    mk = m
                    used.add(i)
                    break
            if mk and mk["k"] == "SEC" or (l["x"] < 80 and sec_of(t) and len(t) < 12):
                sec, cur, item = sec_of(t) or t, None, None
                continue
            if paper is None:
                continue
            if mk and mk["k"] == "NUM":
                cur = {"paper": paper, "sec": sec or "單選", "teacher": teacher, "stem": [t], "stmts": [], "opts": [],
                       "figs": [], "page": pi + 1}
                qs.append(cur)
                item = cur["stem"]
            elif mk and mk["k"] in ("OPT", "STM") and cur is not None:
                # 敘述編號只會在選項之前；選項開始後再出現窄的標記（例如較窄的 (E)）仍是選項
                lst = cur["opts"] if mk["k"] == "OPT" or cur["opts"] else cur["stmts"]
                lst.append([t])
                item = lst[-1]
            elif item is not None:
                item.append(t)
        # 沒對到文字的標記（例如選項整行空白）→ 補空選項，保持字母順序
        for i, m in enumerate(marks):
            if i not in used and m["k"] == "OPT" and cur is not None:
                pass
    for q in qs:
        q["stem"] = join(q["stem"])
        q["stmts"] = [join(s) for s in q["stmts"]]
        q["opts"] = [join(o) for o in q["opts"]]
        if len(q["stmts"]) == 1:     # 組合題至少 2 條敘述；只有 1 條是選項字母圖印壞（「( )」）的 (A)
            q["opts"] = q["stmts"] + q["opts"]
            q["stmts"] = []
        if not q["opts"]:
            q["stem"], q["opts"] = split_inline(q["stem"])
    return qs


def split_inline(text):
    """選項直接打在文字裡（「…何者正確？(A) xx (B) yy」）→ (題幹, [選項])。至少要有 (A)(B) 才拆。"""
    pos, start = [], 0
    for k in "ABCDEF":
        m = re.compile(r"[(（]" + k + r"[)）]").search(text, start)
        if not m:
            break
        pos.append(m)
        start = m.end()
    if len(pos) < 2:
        return text, []
    opts = [text[a.end():(pos[i + 1].start() if i + 1 < len(pos) else len(text))].strip() for i, a in enumerate(pos)]
    return text[:pos[0].start()].strip(), opts


def join(parts):
    """PDF 斷行接回：中文直接接，英文字之間補空白。"""
    s = ""
    for p in parts:
        p = p.strip()
        if s and re.search(r"[A-Za-z0-9,.)）]$", s) and re.match(r"[A-Za-z0-9(（]", p):
            s += " "
        s += p
    return s


# ---------------------------------------------------------------- 詳解 PDF
ANS_RE = re.compile(r"^(?:[A-F](?:\s*[/、,]\s*[A-F])*|[A-F]{2,6}|[OX]|缺|沒有答案|無)$")


def row_rules(page):
    """詳解表的橫線 → (每列分隔線的 y, 題號欄右界, 答案欄右界)。
    欄寬每份卷不同（B09 是 64|87|109|532，其他多半 64|106|149|532），從線段讀出來；沒有答案欄的表兩個右界相同。"""
    segs = []
    for dr in page.get_drawings():
        for it in dr["items"]:
            if it[0] == "l" and abs(it[1].y - it[2].y) < 1:
                segs.append((it[1].y, min(it[1].x, it[2].x), max(it[1].x, it[2].x)))
            elif it[0] == "re" and it[1].height < 2:
                segs.append((it[1].y0, it[1].x0, it[1].x1))
    first = [(y, x0, x1) for y, x0, x1 in segs if 58 <= x0 <= 70 and 80 <= x1 <= 112]
    ys = []
    for y in sorted(y for y, _, _ in first):
        if not ys or y - ys[-1] > 2:
            ys.append(y)
    if not first:
        return ys, 106, 149
    b1 = max(set(round(x1) for _, _, x1 in first if x1 > 75), key=[round(x1) for _, _, x1 in first].count)
    nxt = [x1 for y, x0, x1 in segs if abs(x0 - b1) <= 3 and x1 - x0 > 5]
    b2 = min(nxt) if nxt and min(nxt) < 200 else b1
    return ys, b1, b2


def parse_answers(doc, tmp, imgs):
    """→ (rows, grids)
    rows: {(paper, sec): {num: {"ans", "explain", "eimgs", "page"}}}
    grids: {paper: [(sec, 答案)…]}（簡答表，依順序）
    詳解表三欄：題號 x<106｜答案 106–149｜詳解 ≥149；用表格橫線切列（儲存格常垂直置中，詳解第一行可能比題號高）。"""
    import fitz, bisect
    rows = {}
    paper = sec = None
    row = None
    for pi in range(3, len(doc)):
        page = doc[pi]
        lines = [l for l in lines_of(page) if not is_pageno(l, page)]
        rules, B1, B2 = row_rules(page)
        band_of = lambda y: bisect.bisect_right(rules, y)
        bands = {}
        for l in lines:
            bands.setdefault(band_of(l["y"] + 2), []).append(l)
        band_row = {}
        for bi in sorted(bands):
            bl = sorted(bands[bi], key=lambda l: (round(l["y"]), l["x"]))
            rest = []
            for l in bl:
                t = l["t"]
                m = re.fullmatch(r"(B\d\d) ?詳解", t)
                tt = teacher_title(t) if l["x"] > 100 else None
                if m or tt:
                    paper = m.group(1) if m else "T:" + tt[0] + "/" + tt[1]
                    sec, row = "單選", None
                    rows.setdefault((paper, sec), {})
                elif l["x"] < 110 and sec_of(t) and len(t) <= 10 and not re.match(r"\d", t):
                    if not ("答案" in t or "、" in t):      # 「單選題答案」「單選題、多選題」是簡答表的標題
                        sec, row = sec_of(t), None
                        rows.setdefault((paper, sec), {})
                else:
                    rest.append(l)
            if paper is None or not rest:
                continue
            col1 = [l for l in rest if l["spans"][0]["bbox"][0] < B1 - 2]
            c1 = " ".join(l["t"] for l in col1)
            if re.search(r"\d+-\d+|多選|複選|題號|^題", c1) or any(l["t"] in ("題號", "答案", "詳解") for l in rest):
                continue        # 簡答表或表頭
            m = re.match(r"^(\d{1,3})(?:\s+(.*))?$", col1[0]["spans"][0]["text"].strip()) if col1 else None
            if m:
                row = {"ans": "", "explain": [], "eimgs": [], "page": pi + 1}
                rows[(paper, sec)][int(m.group(1))] = row
                tail = ((m.group(2) or "") + "".join(s["text"] for s in col1[0]["spans"][1:])).strip()
                if tail:        # 「12 D (D) 1.術中…」：題號、答案、詳解擠在同一行
                    m2 = re.match(r"^([A-F](?:/[A-F])*|[A-F]{2,6}|[OX]|缺|[沒有答案]{1,4})(?:\s+|$)(.*)$", tail)
                    if m2:
                        row["ans"] = m2.group(1)
                        tail = m2.group(2).strip()
                    if tail:
                        row["explain"].append(tail)
                rest = [l for l in rest if l is not col1[0]]
            if row is None:
                continue
            band_row[bi] = row
            for l in rest:
                if B2 > B1 and B1 - 8 <= l["x"] < B2 and l["x1"] < B2 + 6 and len(l["t"]) <= 12:
                    row["ans"] += l["t"].replace(" ", "")
                else:
                    row["explain"].append(l["t"])
        # 詳解附圖：歸到圖所在那一列；跨頁接續的列也算
        boxes = [fitz.Rect(im["bbox"]) & page.rect for im in page.get_image_info()]
        for k, r in enumerate(boxes):
            if r.width < 30 or r.height < 20:
                continue
            if any(j != k and abs(o) > abs(r) and abs(o & r) >= 0.5 * abs(r) for j, o in enumerate(boxes)):
                continue        # 疊在大圖上的「(A)」標籤：裁大圖時會一起渲染
            target = band_row.get(band_of((r.y0 + r.y1) / 2)) or (row if not band_row else None)
            if target is None:
                continue
            name = f"{IMG}-e-p{pi + 1}-{int(r.y0)}"
            path = pathlib.Path(tmp) / f"{name}.png"
            if crop(page, fitz.Rect(max(r.x0, 145), r.y0, r.x1, r.y1), str(path)):
                imgs[name] = path
                target["eimgs"].append(name)
    for d in rows.values():
        for rw in d.values():
            rw["explain"] = join_expl(rw["explain"])
            a = nfkc(rw["ans"]).upper().replace(" ", "")
            rw["ans"] = "沒有答案" if re.fullmatch(r"[沒有答案]+", a) else a
    return rows, parse_grids(doc)


def parse_grids(doc):
    grids, paper = {}, None
    for pi in range(3, len(doc)):
        toks = [t.strip() for t in doc[pi].get_text().split("\n") if t.strip()]
        i = 0
        while i < len(toks):
            t = toks[i]
            m = re.fullmatch(r"(B\d\d) ?詳解", t)
            tt = teacher_title(t)
            if m or tt:
                paper = m.group(1) if m else "T:" + tt[0] + "/" + tt[1]
                grids.setdefault(paper, [])
                i += 1
                continue
            m = re.fullmatch(r"(\d+)-(\d+)", t)
            if m and paper:
                a, b = int(m.group(1)), int(m.group(2))
                ans = toks[i + 1:i + 1 + (b - a + 1)]
                # 簡答表最後一格可能比題號範圍少（例如 1-10 只有 3 題）：收到不像答案的為止
                got = []
                for x in toks[i + 1:i + 1 + (b - a + 1)]:
                    if not ANS_RE.match(x.replace(" ", "")) and x not in ("缺",):
                        break
                    got.append(x.replace(" ", ""))
                grids[paper] += [("", g) for g in got]
                i += 1 + len(got)
                continue
            if t in ("多選", "複選") and paper:
                j = i + 1
                while j < len(toks) and ANS_RE.match(toks[j].replace(" ", "")):
                    grids[paper].append(("多選", toks[j].replace(" ", "")))
                    j += 1
                i = j
                continue
            i += 1
    return grids


def join_expl(parts):
    out = []
    for p in parts:
        p = p.strip()
        # 新的一點（(A)、1.、【出處】、•）另起一行，其餘接回上一行
        if not out or re.match(r"^(\([A-F1-9]\)|（[A-F1-9]）|[A-F][.、)]|\d+[.、)]|【|•|‧|-|→|※|Ans|Treatment|註)", p):
            out.append(p)
        else:
            out[-1] = join([out[-1], p])
    return "\n".join(out)


# ---------------------------------------------------------------- 合併
def parse(q_pdf, a_pdf, errs, warns, cfg=ANE):
    import fitz
    global NAMES, IMG
    NAMES, IMG = cfg.get("names", ()), cfg["img"]
    S = cfg["subject"]
    tmp = tempfile.mkdtemp(prefix=f"{IMG}-img-")
    imgs = {}
    qd, ad = fitz.open(q_pdf), fitz.open(a_pdf)
    raw = parse_questions(qd, tmp, imgs)
    rows, grids = parse_answers(ad, tmp, imgs)
    # 各老師舊題：題目卷與詳解卷依出現順序一一對應
    t_titles_q = []
    for q in raw:
        if q["paper"] == "T" and (not t_titles_q or t_titles_q[-1] != q["teacher"]):
            t_titles_q.append(q["teacher"])
    t_keys_a = [k for k in dict.fromkeys(p for p, s in rows) if k and k.startswith("T:")]
    if len(t_titles_q) != len(t_keys_a):
        errs.append(f"{S}：老師舊題段數 題目 {len(t_titles_q)} ≠ 詳解 {len(t_keys_a)}")
    tmap = dict(zip(t_titles_q, t_keys_a))
    for tq, ta in tmap.items():
        if re.sub(r"[/／\s]", "", tq[1]) != re.sub(r"[/／\s]|（.*", "", ta.split("/", 1)[1]) and tq[0] not in ta:
            warns.append(f"{S}：老師段落對應可疑 {tq} ↔ {ta}")

    qs, skipped, counters, gpos = [], 0, {}, {}
    for q in raw:
        akey = tmap.get(q["teacher"]) if q["paper"] == "T" else q["paper"]
        if akey is None:
            errs.append(f"{S} p{q['page']}: 找不到對應的詳解段落")
            continue
        ck = (akey, q["sec"])
        counters[ck] = counters.get(ck, 0) + 1
        counters[(akey, "*")] = counters.get((akey, "*"), 0) + 1
        local, glob = counters[ck], counters[(akey, "*")]
        num = glob if q["paper"] in CONTINUOUS else local
        sec_rows = rows.get((akey, q["sec"])) if q["paper"] not in CONTINUOUS else rows.get((akey, "單選"))
        if sec_rows is None and q["sec"] != "問答":
            sec_rows = rows.get((akey, "單選"))
            num = glob
        row = (sec_rows or {}).get(num)
        # 簡答表位置：問答題不在簡答表裡
        g = None
        if q["sec"] != "問答":
            gpos[akey] = gpos.get(akey, 0) + 1
            gl = grids.get(akey, [])
            g = gl[gpos[akey] - 1][1] if gpos[akey] <= len(gl) else None
        if q["stem"].strip() in MISSING or re.fullmatch(r"[（(]?缺[）)]?", q["stem"].strip()):
            skipped += 1
            continue
        if cfg["teacher_only"] and q["paper"] != "T":
            continue
        if q["paper"] == "T":
            code = "T%02d" % (t_titles_q.index(q["teacher"]) + 1)
            title = q["teacher"][1] if S == "麻醉" else PRETTY.get(q["teacher"], q["teacher"][1])
            label = f"{code} {title}（{q['teacher'][0].replace('老師', '')}）"
            origin = "各老師舊題"
            where = f"{S.replace('線學上', '')}考古・{q['teacher'][0]}／{title} 第 {num} 題"
        else:
            code = q["paper"]
            label = f"{code} 卷"
            origin = "歷屆考卷"
            where = f"麻醉考古 {q['paper']}・{q['sec']}第 {num} 題" + (f"（{q['teacher'][0]}）" if q["teacher"] else "")
        qid = f"{cfg['id']}-{code}-{ {'單選': 'S', '多選': 'M', '問答': 'Q', '是非': 'T'}.get(q['sec'], 'S')}{local:02d}"
        ans = row["ans"] if row else ""
        if g and ans and g != ans and not (g in ("缺", "X") and ans in ("", "沒有答案", "缺")):
            warns.append(f"{qid}（p{q['page']}）：詳解表答案 {ans} ≠ 簡答表 {g}")
        if not ans and g:
            ans = g
        explain = (row["explain"] if row else "") or "（原檔沒有這題的詳解）"
        if ans and re.fullmatch(r"[A-F/]+", ans):            # B09 詳解開頭重複寫答案（「C (C) Highly…」）
            explain = re.sub(r"^" + re.escape(ans) + r"\s+(?=\S)", "", explain)
        explain = re.sub(r"[\U0001D400-\U0001D7FF]", lambda m: unicodedata.normalize("NFKC", m.group()), explain)
        eimgs = row["eimgs"] if row else []
        stem = q["stem"]
        if q["stmts"]:
            stem += "\n" + "\n".join(f"({i}) {s}" for i, s in enumerate(q["stmts"], 1))
        keys = [chr(65 + i) for i in range(len(q["opts"]))]
        opts = [o if o not in MISSING else "（原卷缺）" for o in q["opts"]]
        lost = sum(o == "（原卷缺）" for o in opts)
        letters = re.findall(r"[A-F]", ans) if ans not in ("缺", "沒有答案", "無") else []
        note, accept, qtype = "", None, None
        if q["sec"] == "是非" and not opts and ans in ("O", "X"):
            qtype = "是非"
        elif q["sec"] == "問答" or not opts:
            qtype = "字卡"
        elif not letters or any(k not in keys for k in letters) or lost * 2 >= len(opts) or ans in ("X",):
            qtype = "字卡"
            note = "（原卷選項缺漏或沒有標準答案，請看詳解自己判斷）"
            if letters and any(k not in keys for k in letters):
                warns.append(f"{qid}（p{q['page']}）：答案 {ans} 不在選項 {keys}，改成字卡")
        elif re.fullmatch(r"[A-F]", ans):
            qtype = "多選" if q["sec"] == "多選" else "單選"
        elif re.fullmatch(r"[A-F]{2,}", ans):
            qtype = "多選"
        elif "/" in ans:
            qtype, accept = "單選", letters
            note = f"詳解標示「{ans}」，選其中任一個都算對。"
            ans = letters[0]
        else:
            errs.append(f"{qid}: 看不懂的答案 {ans!r}")
            continue
        base = {"id": qid, "bank": cfg["bank"], "subject": S, "lecture": label, "code": code, "origin": origin,
                "repeat": 0, "direction": "", "imgs": q["figs"], "eimgs": eimgs}
        if qtype == "字卡":
            esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            front = stem + ("\n" + "\n".join(f"({k}) {t}" for k, t in zip(keys, opts)) if opts else "")
            back = ((note + "\n") if note else "") + (f"答案：{ans}\n" if ans and ans not in ("缺",) and q["sec"] != "問答" else "") + explain
            qs.append({**base, "type": "字卡", "answer": "", "options": [],
                       "stem": esc(front).replace("\n", "<br>"), "explain": esc(back).replace("\n", "<br>"),
                       "source": "", "tags": where})
        else:
            if qtype == "多選":
                ans = "".join(sorted(set(letters)))
            qs.append({**base, "type": qtype, "answer": ans, **({"accept": accept} if accept else {}),
                       "stem": stem, "options": [{"k": k, "t": t} for k, t in zip(keys, opts)],
                       "explain": (note + "\n" if note else "") + explain, "source": where})
    # 簡答表題數和題目卷題數對不上 → 題目切錯了
    for akey, gl in grids.items():
        if gl and gpos.get(akey, 0) < len(gl):      # 題目比簡答表少 → 有題目沒切到（多的通常是缺題或問答題，不在簡答表）
            warns.append(f"{S} {akey}：題目卷非問答題 {gpos.get(akey, 0)} 題，簡答表 {len(gl)} 格")
    return qs, imgs, skipped
