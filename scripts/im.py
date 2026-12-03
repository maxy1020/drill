"""內科核心考古：讀 Codex 前處理的 內科/_export/questions.jsonl → 題目。

修正前處理已知的問題：
- 「(1)(2)(3)(4) 敘述＋組合選項」題被拆成 7–8 個選項 → 前面是敘述（併回題幹），最後 4 個才是選項 A–D
- 原檔缺題（題幹只有「缺」「亡佚」）→ 略過
- 「承上」題沒附圖 → 沿用上一題的圖
- 選項佚失或沒有標準答案 → 翻面問答（字卡）
- 「A/D」兩個答案都對 → accept；「B/X」「A?」→ 取字母、解析前加註
圖片：回傳 (題目, {圖片名稱: 檔案路徑})，由 build.py 逐張加密。
"""
import json, re, pathlib, unicodedata

LOST = {"缺", "亡佚"}


def nfkc(s):
    return unicodedata.normalize("NFKC", s or "").strip()


def parse(export_dir, errs):
    rows = [json.loads(l) for l in (export_dir / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    papers = {p["paper"]: p for p in json.loads((export_dir / "papers.json").read_text(encoding="utf-8"))}
    qs, imgs, prev, skipped = [], {}, {}, 0
    for r in rows:
        stem = r["stem"].strip()
        if stem in LOST:
            skipped += 1
            continue
        opts = [o["t"].strip() for o in r["options"]]
        keys = [nfkc(o["k"]).upper() for o in r["options"]]     # 保留原卷字母（例如缺 C 時是 A B D E）
        if len(opts) > 5:                                   # 敘述＋組合選項
            stmts, opts = opts[:-4], opts[-4:]
            keys = ["A", "B", "C", "D"]
            stem += "\n" + "\n".join(f"({i}) {t}" for i, t in enumerate(stmts, 1))
        if len(set(keys)) != len(keys) or not all(re.fullmatch(r"[A-E]", k) for k in keys):
            errs.append(f"{r['id']}: 選項字母異常 {keys}")
        lost_opts = len(opts) <= 1 and all(re.search(r"佚失|缺", t) for t in opts)
        if lost_opts:
            opts, keys = [], []
        q_imgs = list(r["images"])
        if not q_imgs and re.match(r"^(承上|同上)", stem) and r["paper"] in prev:
            q_imgs = prev[r["paper"]]
        if q_imgs:
            prev[r["paper"]] = q_imgs
        ans_raw = nfkc(r["answer"]).upper()
        letters = re.findall(r"[A-E]", ans_raw)
        note, accept, qtype, ans = "", None, "單選", ""
        said = sorted(set(re.findall(r"\(([A-E])\)\s*正確", r["explain"])))
        if not letters and len(said) == 1 and said[0] in keys:   # 簡答表沒答案、但詳解寫明「(D) 正確」
            letters, ans_raw = said, said[0]
            note = f"簡答表標「{r['answer'] or '空白'}」，依詳解「({said[0]}) 正確」計分。"
        if not opts or not letters or any(k not in keys for k in letters):
            qtype = "字卡"
            note = "（原檔沒有選項或標準答案，請看詳解自己判斷）"
        elif re.fullmatch(r"[A-E]", ans_raw):
            ans = ans_raw   # note 可能來自上面「依詳解」
        elif re.fullmatch(r"[A-E]{2,}", ans_raw):
            qtype, ans = "多選", ans_raw
        elif re.fullmatch(r"[A-E](/[A-E])+", ans_raw):
            ans, accept = letters[0], letters
            note = f"詳解標示「{r['answer']}」，選其中任一個都算對。"
        else:                                               # B/X、A? 之類
            ans = letters[0]
            note = f"詳解標示的答案是「{r['answer']}」（有疑義），這裡以 {ans} 計分。"
        explain = r["explain"].strip() or "（原檔沒有這題的詳解）"
        # 詳解開頭重複寫答案（例如「B/X 臨床上…」）→ 去掉
        explain = re.sub(r"^" + re.escape(r["answer"].strip()) + r"\s+", "", explain) if r["answer"].strip() else explain
        paper = r["paper"]                                  # B05-A
        code = paper.replace("-", "")
        names = []
        for rel in q_imgs:
            n = pathlib.Path(rel).stem
            imgs[n] = export_dir / rel
            names.append(n)
        enames = []
        for rel in r.get("explain_images", []):
            n = pathlib.Path(rel).stem
            imgs[n] = export_dir / rel
            enames.append(n)
        for n, p in [(n, imgs[n]) for n in names + enames]:
            if not p.exists():
                errs.append(f"{r['id']}: 找不到圖片 {p}")
        src = f"內科核心考古 {code}・第 {r['num']} 題（PDF p.{r['q_page']}）" + (f"｜出處：{r['source']}" if r.get("source") else "")
        base = {
            "id": r["id"], "bank": "考古", "subject": "內科", "lecture": f"{code} " + re.sub(r"^B\d\d\s*|內科核心課程筆試", "", papers.get(paper, {}).get("title", "")).strip(),
            "code": code, "origin": paper.split("-")[0], "repeat": 0, "direction": "",
            "imgs": names, "eimgs": enames,
        }
        if qtype == "字卡":
            front = stem + ("\n" + "\n".join(f"({k}) {t}" for k, t in zip(keys, opts)) if opts else "")
            esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            qs.append({**base, "type": "字卡", "answer": "", "options": [],
                       "stem": esc(front).replace("\n", "<br>"),
                       "explain": esc(note + "\n" + explain).replace("\n", "<br>"),
                       "source": "", "tags": src})
        else:
            qs.append({**base, "type": qtype, "answer": ans, **({"accept": accept} if accept else {}),
                       "stem": stem, "options": [{"k": k, "t": t} for k, t in zip(keys, opts)],
                       "explain": (note + "\n" if note else "") + explain, "source": src})
    return qs, imgs, skipped
