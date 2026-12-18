"""急診考古：解析 門診急診/急診/題目/急診考古彙整.md → 題目。

同一題在好幾屆出現過只收一次，papers 記下每一屆的題號（[{code, name, num}]）；
網頁選任何一屆都會出，全選時不會重複。MD 每題的格式：

  ### E001｜單選                       ← 題型：單選／多選／字卡（問答題，翻面看答案）
  - 出處：B11-13、MED98-13              ← 考卷-題號
  - 各屆差異：……                       ← 可省略
  （空行）
  題幹（可多行，含 A. B. C. 敘述）
  （空行）
  (1) 選項一                            ← 原卷 ①②③；網站顯示成 A B C
  (2) 選項二
  （空行）
  **答案：2**                           ← 多選寫 1、3；有爭議時後面加（爭議：……），仍以原卷答案計分
  （空行）
  **詳解**
  ……（到下一個 ### 或 ## 為止）
  ![圖說](急診考古圖/er-b09-26.jpg)    ← 可省略；檔名限英數與 -，顯示在詳解下方
"""
import re

NAMES = {"B11": "B11 卷", "B10": "B10 卷", "B09": "B09 整理", "B05": "B05 卷", "B02": "B02 卷（MED100）",
         "MED99": "MED99 卷", "MED98": "MED98 卷", "MED97": "MED97 卷"}
TYPES = {"單選", "多選", "字卡"}


def html(s):
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)


IMG = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)\s*$", re.M)


def parse(path, errs):
    """→ (題目, {圖名: 圖檔路徑})"""
    qs, imgs = [], {}
    text = path.read_text(encoding="utf-8")
    for block in re.split(r"^### ", text, flags=re.M)[1:]:
        block = re.split(r"^## ", block, flags=re.M)[0]
        head, body = block.split("\n", 1)
        m = re.fullmatch(r"(E\d{3})｜(\S+)", head.strip())
        if not m:
            errs.append(f"急診：標題格式錯誤：{head[:40]}")
            continue
        qid, typ = m.groups()
        bad = lambda t: errs.append(f"急診 {qid}：{t}")
        if typ not in TYPES:
            bad(f"題型錯誤 {typ}")
        parts = re.split(r"^\*\*詳解\*\*\s*$", body, flags=re.M)
        if len(parts) != 2 or not parts[1].strip():
            bad("缺詳解")
            continue
        eimgs = []
        for _, rel in IMG.findall(parts[1]):
            f = path.parent / rel
            if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", f.stem) or f.suffix != ".jpg" or not f.is_file():
                bad(f"附圖不存在或檔名不合規則 {rel}")
                continue
            imgs[f.stem] = f
            eimgs.append(f.stem)
        parts[1] = IMG.sub("", parts[1])
        top, explain = parts[0], re.sub(r"\n{2,}", "\n", re.sub(r"^---\s*$", "", parts[1], flags=re.M).strip())
        a = re.search(r"^\*\*答案：(.+?)\*\*(（爭議：.+）)?\s*$", top, flags=re.M)
        if typ != "字卡" and not a:
            bad("缺答案")
            continue
        if a and a[2]:                       # 有爭議的題仍以原卷答案計分，爭議寫在詳解第一行
            explain = a[2] + "\n" + explain
        top = top[:a.start()] if a else top
        src = re.search(r"^- 出處：(.+)$", top, flags=re.M)
        diff = re.search(r"^- 各屆差異：(.+)$", top, flags=re.M)
        papers = []
        for s in (src.group(1).split("、") if src else []):
            pm = re.fullmatch(r"(B\d\d|MED\d\d)-(\d+)", s.strip())
            if not pm or pm[1] not in NAMES:
                bad(f"出處格式錯誤 {s}")
                continue
            papers.append({"code": pm[1], "name": NAMES[pm[1]], "num": int(pm[2])})
        if not papers:
            bad("缺出處")
        rest = [l.rstrip() for l in top.split("\n") if not re.match(r"^- (出處|各屆差異)：", l)]
        stem, opts = [], []
        for l in rest:
            o = re.match(r"^\((\d)\) (.+)$", l)
            if o:
                if int(o[1]) != len(opts) + 1:
                    bad(f"選項編號不連續 {l[:20]}")
                opts.append(o[2].strip())
            elif l.strip():
                if opts:
                    opts[-1] += " " + l.strip()
                else:
                    stem.append(l.strip())
        if not stem:
            bad("缺題幹")
        source = "急診考古 " + "、".join(f"{p['code']} 第 {p['num']} 題" for p in papers)
        if diff:
            source += f"｜各屆差異：{diff[1]}"
        base = {"id": f"ER-{qid}", "bank": "考古", "subject": "急診", "lecture": papers[0]["name"] if papers else "",
                "code": papers[0]["code"] if papers else "", "papers": papers, "origin": "急診考古",
                "repeat": len({p["code"] for p in papers}), "direction": "", **({"eimgs": eimgs} if eimgs else {})}
        if typ == "字卡":
            qs.append({**base, "type": "字卡", "answer": "", "options": [], "stem": html("\n".join(stem)),
                       "explain": html(explain), "source": "", "tags": source})
            continue
        K = "ABCDEF"
        nums = re.findall(r"\d", a[1])
        accept = None
        if not nums or any(not 1 <= int(n) <= len(opts) for n in nums):
            bad(f"答案 {a[1]} 不在選項範圍（{len(opts)} 個選項）")
            continue
        letters = [K[int(n) - 1] for n in nums]
        if "或" in a[1]:
            accept, ans = letters, letters[0]
        else:
            ans = "".join(letters)
        if typ == "單選" and len(ans) != 1 or typ == "多選" and len(ans) < 2:
            bad(f"{typ}題答案數不對：{a[1]}")
        qs.append({**base, "type": typ, "answer": ans, **({"accept": accept} if accept else {}), "stem": "\n".join(stem),
                   "options": [{"k": K[i], "t": t} for i, t in enumerate(opts)], "explain": explain, "source": source})
    ids = [q["id"] for q in qs]
    for i in {i for i in ids if ids.count(i) > 1}:
        errs.append(f"急診：{i} 重複")
    return qs, imgs
