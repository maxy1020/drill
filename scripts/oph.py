"""眼科考古：解析 門診急診/眼科/眼科考古題與詳解整理.md → 題目（每份考卷一組）。

第 1–20 題：MD 依「變體 [卷別]」整理，這裡展開成每份卷各自的版本（單選）。
第 21–22 題、第 23 題晨會題：問答 → 字卡（翻面看答案）。
"""
import base64, io, re, pathlib

YEAR = {"08": "112 學年度", "09": "113 學年度"}
TAG = {"113": "09F4"}                    # MD 把 113 學年那份寫成「113」，來源檔註明推測為 09F4
NOTE = {"09F4": "（卷別推測）"}


def md_clean(s):
    s = s.replace("`", "")
    s = re.sub(r"(?<!\*)\*(?!\*)([^*]+?)(?<!\*)\*(?!\*)", r"\1", s)   # *斜體* → 純文字
    return s.strip()


def bullets(lines):
    """MD 巢狀清單 → 純文字行（・ 開頭，第二層縮排）。"""
    out = []
    for l in lines:
        if not l.strip() or l.strip() == "---":
            continue
        ind = len(l) - len(l.lstrip(" "))
        t = md_clean(re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", l))
        num = re.match(r"^\s*(\d+)\.\s", l)
        lead = f"{num.group(1)}. " if num else "・"
        out.append(("　" * max(0, ind // 2 - 1)) + lead + t)
    return out


def tags_of(s):
    return [TAG.get(t.strip(), t.strip()) for t in s.split("/")]


def paper_meta(p):
    return f"{p} 卷{NOTE.get(p, '')}", YEAR.get(p[:2], "")


def parse_mc(block, num, errs):
    lines = block.split("\n")
    stem = next((md_clean(l.strip()[2:-2]) for l in lines if re.fullmatch(r"\*\*.+\*\*", l.strip())), "")
    variants, cur, i, expl = [], None, 0, []
    same = re.search(r"（各組皆同 `\[([^\]]+)\]`", block)
    if same:
        cur = {"label": "", "tags": tags_of(same.group(1)), "opts": {}, "ans": "", "notes": []}
        variants.append(cur)
    while i < len(lines):
        l = lines[i]
        m = re.match(r"^- \*\*((?:變體|標準版)[^`]*?)\s*`\[([^\]]+)\]`\*\*(.*)$", l)
        if m:
            cur = {"label": m.group(1).strip(), "tags": tags_of(m.group(2)), "opts": {}, "ans": "", "notes": [], "tail": m.group(3)}
            variants.append(cur); i += 1; continue
        if re.match(r"^- \*\*詳解[^*]*\*\*：", l):
            first = re.sub(r"^- \*\*詳解[^*]*\*\*：", "", l).strip()
            rest = []
            i += 1
            while i < len(lines) and lines[i].strip() != "---":
                rest.append(lines[i]); i += 1
            expl = ([md_clean(first)] if first else []) + bullets(rest)
            continue
        s = re.sub(r"^\s*- ", "", l) if re.match(r"^\s*- ", l) else None
        if s is not None and cur is not None:
            o = re.match(r"^\(([A-D])\) (.+)$", s)
            cp = re.match(r"^((?:\([A-D]\))+) 同變體 ([A-Z])", s)
            ch = re.match(r"^\(([A-D])\) 選項改為「(.+)」，其餘", s)
            a = re.match(r"^\*\*正確答案：\(([A-D])\)\*\*(.*)$", s)
            if cp:
                base = next(v for v in variants if v["label"].startswith("變體 " + cp.group(2)))
                for k in re.findall(r"[A-D]", cp.group(1)):
                    cur["opts"][k] = base["opts"][k]
            elif ch:
                base = variants[0]
                cur["opts"].update({k: v for k, v in base["opts"].items() if k not in cur["opts"]})
                cur["opts"][ch.group(1)] = md_clean(ch.group(2))
            elif o and not s.startswith("**"):
                cur["opts"][o.group(1)] = md_clean(o.group(2))
            elif a:
                cur["ans"] = a.group(1)
                if a.group(2).strip():
                    cur["notes"].append(md_clean(a.group(2).strip("（）() ")))
            elif s.startswith("> "):
                cur["notes"].append(md_clean(s[2:].replace("**", "")))
        i += 1
    # 標題後的附註：某卷「應同此版」、某卷「僅 (X) 改寫為…」
    extra = []
    for v in variants:
        tail = v.get("tail", "")
        for p in re.findall(r"`(\w+)`[^）]*應同此版", tail):
            v["tags"].append(p)
            v.setdefault("tagnote", {})[p] = "原卷此頁缺，依手寫答案推測同此版"
        r = re.search(r"`(\w+)` 僅 \(([A-D])\) 改寫為「(.+?)」，答案仍為 ([A-D])", tail)
        if r:
            p, k, phrase, ans = r.groups()
            old = v["opts"][k]
            anchor = phrase[-6:]
            j = old.find(anchor)
            st = old.rfind("，", 0, j) + 1
            if j < 0 or st <= 0:
                errs.append(f"眼科第 {num} 題：無法套用 {p} 的改寫")
                continue
            o2 = dict(v["opts"]); o2[k] = old[:st] + phrase + old[j + len(anchor):]
            extra.append({"label": v["label"] + "（改寫）", "tags": [p], "opts": o2, "ans": ans, "notes": []})
    variants += extra
    # 題幹：「何者正確／不正確」寫在變體標題裡（第 10、20 題）
    out = []
    for v in variants:
        ask = re.search(r"（問「(.+?)」）", v["label"])
        st = stem
        if st.endswith("...") or st.endswith("…"):
            st = st.rstrip(".…") + ("，" + ask.group(1) if ask else "")
        keys = sorted(v["opts"])
        if keys != ["A", "B", "C", "D"] or v["ans"] not in keys:
            errs.append(f"眼科第 {num} 題 {v['label'] or '各組皆同'}：選項 {keys} 或答案 {v['ans']} 不完整")
            continue
        for p in v["tags"]:
            out.append({"paper": p, "num": num, "stem": st, "label": re.sub(r"（問「.+?」）", "", v["label"]),
                        "opts": [{"k": k, "t": v["opts"][k]} for k in keys], "ans": v["ans"],
                        "notes": v["notes"] + ([v["tagnote"][p]] if p in v.get("tagnote", {}) else []),
                        "same": [t for t in v["tags"] if t != p], "expl": expl})
    return out


def html(lines):
    s = "<br>".join(lines)
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)


def parse(path, img_dir, errs):
    text = path.read_text(encoding="utf-8")
    p1 = text.split("## 第一部分", 1)[1].split("## 第二部分", 1)[0]
    p2 = text.split("## 第二部分", 1)[1].split("## 第三部分", 1)[0]
    p3 = text.split("## 第三部分", 1)[1]
    mcs = []
    for num, block in re.findall(r"^### 第 (\d+) 題\n(.*?)(?=^### |\Z)", p1, flags=re.M | re.S):
        mcs += parse_mc(block, int(num), errs)
    papers = sorted({q["paper"] for q in mcs})
    img = None
    for ref in re.findall(r"!\[[^\]]*\]\(\./images/([^)]+)\)", p1):
        img = encode_img(img_dir / ref, errs)
    qs = []
    for q in mcs:
        lec, year = paper_meta(q["paper"])
        expl = q["notes"] + q["expl"]
        src = f"眼科考古 {q['paper']} 卷・第 {q['num']} 題" + (f"｜{q['label']}" if q["label"] else "") \
            + (f"｜同版本：{'、'.join(q['same'])}" if q["same"] else "｜只有這份卷是這個版本")
        qs.append({
            "id": f"OPH-{q['paper']}-{q['num']:02d}", "bank": "考古", "type": "單選", "subject": "眼科",
            "lecture": lec, "code": q["paper"], "origin": year, "repeat": 0, "direction": "",
            "answer": q["ans"], "stem": q["stem"], "options": q["opts"],
            "explain": "\n".join(expl), "source": src,
            **({"img": img} if q["num"] == 20 and img else {}),
        })
    # 第 21、22 題：每份卷都有
    for num, block in re.findall(r"^### 第 (\d+) 題（[^）]*）\n(.*?)(?=^### |\Z)", p2, flags=re.M | re.S):
        lines = block.strip().split("\n")
        front = [md_clean(l.strip()[2:-2]) for l in lines if re.fullmatch(r"\*\*.+\*\*", l.strip())]
        k = next(i for i, l in enumerate(lines) if l.startswith("- **原檔詳解"))
        back = bullets(lines[k + 1:])
        for p in papers:
            lec, year = paper_meta(p)
            qs.append(card(f"OPH-{p}-{num}", p, lec, year, front, back, f"眼科考古 {p} 卷・第 {num} 題（每份卷都有）"))
    # 第 23 題：各卷晨會題，每小題一張
    for tag, head, block in re.findall(r"^### \d+\. `\[([^\]]+)\]`([^\n]*)\n(.*?)(?=^### |\Z)", p3, flags=re.M | re.S):
        p = tags_of(tag.split("/")[-1])[0] if "113" not in tag else "09F4"
        lec, year = paper_meta(p)
        note = "（原檔註：題意大概，解答僅供參考）" if "題意大概" in head else ""
        items = re.findall(r"^- \*\*\((\d)\) (.+?)\*\*\n(.*?)(?=^- \*\*\(|\Z)", block, flags=re.M | re.S)
        if not items:
            errs.append(f"眼科第 23 題 {tag}：找不到小題")
        for k, q, body in items:
            back = bullets(body.rstrip().split("\n"))
            qs.append(card(f"OPH-{p}-23-{k}", p, lec, year, [f"({k}) " + md_clean(q)], back,
                           f"眼科考古 {p} 卷・第 23 題晨會討論 ({k}){note}"))
    return qs


def card(qid, p, lec, year, front, back, tags):
    return {"id": qid, "bank": "考古", "type": "字卡", "subject": "眼科", "lecture": lec, "code": p,
            "origin": year, "repeat": 0, "direction": "", "answer": "", "stem": html(front),
            "options": [], "explain": html(back), "source": "", "tags": tags}


def encode_img(path, errs):
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
        im.thumbnail((560, 720))
        buf = io.BytesIO(); im.save(buf, "JPEG", quality=80)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception as e:
        errs.append(f"眼科圖片 {path.name}：{e}")
        return None
