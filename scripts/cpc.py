"""CPC 三方出題：解析 cpc/CPC考點整理/CPC1570-1576_三方出題題庫.md → 題目。

MD 結構（scratchpad 的 merge.py 產生）：
  ## CPC1570｜主題                     ← 堂次
  ### 【Claude 出題】                   ← 出題者：Claude／Codex（GPT）／agy（Gemini）
  #### 選擇題
  **Q1.** 題幹（可多行）
  (A) … (E) 選項
  **答案：** B
  **解析：** ……（到下一題為止）
  #### 問答題
  **SA1.** 題目                         ← 做成翻面字卡
  **參考答案：** ……
  **出處：** ……

題號 CPC-1570-C-Q01：堂次＋出題者代號（C=Claude、X=Codex、G=agy）＋題號，重排檔案也不會變，作答紀錄跟著題號。
"""
import re

AUTHORS = {"Claude": "C", "Codex": "X", "agy": "G"}


def html(s):
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)


def parse(path, errs):
    qs = []
    text = path.read_text(encoding="utf-8")
    for sec in re.split(r"^## (?=CPC\d{4}｜)", text, flags=re.M)[1:]:
        head, body = sec.split("\n", 1)
        code, title = head.strip().split("｜", 1)
        lecture = f"{code} {title}"
        for blk in re.split(r"^### 【", body, flags=re.M)[1:]:
            ahead, abody = blk.split("\n", 1)
            name = ahead.split("】")[0].replace(" 出題", "").strip()
            key = next((v for k, v in AUTHORS.items() if name.startswith(k)), None)
            bad = lambda t: errs.append(f"CPC {code} {name}：{t}")
            if not key:
                bad("出題者不明")
                continue
            if "#### 問答題" not in abody:
                bad("缺問答題段")
                continue
            mcq, saq = abody.split("#### 問答題", 1)
            mcq = mcq.split("#### 選擇題", 1)[-1]
            base = {"bank": "考古", "subject": "CPC", "lecture": lecture, "code": code,
                    "origin": f"{name} 出題", "repeat": 0, "direction": ""}
            n_mc = 0
            for n, chunk in re.findall(r"(?ms)^\*\*Q(\d+)\.\*\*(.*?)(?=^\*\*Q\d+\.\*\*|\Z)", mcq):
                where = f"Q{n}"
                parts = re.split(r"^\*\*答案：\*\*", chunk, flags=re.M)
                if len(parts) != 2:
                    bad(f"{where} 缺答案")
                    continue
                top, rest = parts
                am = re.match(r"\s*\(?([A-E])\)?", rest)
                ex = re.search(r"^\*\*解析：\*\*\s*(.+)", rest, flags=re.M | re.S)
                if not am or not ex:
                    bad(f"{where} 答案或解析格式錯誤")
                    continue
                stem, opts = [], []
                for l in top.split("\n"):
                    o = re.match(r"^\(([A-E])\)\s*(.+)$", l.strip())
                    if o:
                        if o[1] != "ABCDE"[len(opts)]:
                            bad(f"{where} 選項順序錯誤 {o[1]}")
                        opts.append(o[2].strip())
                    elif l.strip():
                        (opts.__setitem__(-1, opts[-1] + " " + l.strip()) if opts else stem.append(l.strip()))
                if len(opts) != 5 or not stem:
                    bad(f"{where} 選項數 {len(opts)} 或缺題幹")
                    continue
                explain = re.sub(r"\n{2,}", "\n", re.sub(r"^---\s*$", "", ex[1], flags=re.M)).strip()
                qs.append({**base, "id": f"CPC-{code[3:]}-{key}-Q{int(n):02d}", "type": "單選", "answer": am[1],
                           "stem": "\n".join(stem), "options": [{"k": "ABCDE"[i], "t": t} for i, t in enumerate(opts)],
                           "explain": explain, "source": f"{code}｜{name} 出題 第 {int(n)} 題"})
                n_mc += 1
            n_sa = 0
            for n, chunk in re.findall(r"(?ms)^\*\*SA(\d+)\.\*\*(.*?)(?=^\*\*SA\d+\.\*\*|\Z)", saq):
                parts = re.split(r"^\*\*參考答案：\*\*", chunk, flags=re.M)
                if len(parts) != 2:
                    bad(f"SA{n} 缺參考答案")
                    continue
                stem, back = parts[0].strip(), re.sub(r"^---\s*$", "", parts[1], flags=re.M).strip()
                back = re.sub(r"\n{2,}", "\n", back)
                if not stem or not back:
                    bad(f"SA{n} 缺題目或答案")
                    continue
                qs.append({**base, "id": f"CPC-{code[3:]}-{key}-SA{int(n)}", "type": "字卡", "answer": "", "options": [],
                           "stem": html(stem), "explain": html(back), "source": "",
                           "tags": f"{code}｜{name} 出題 問答第 {int(n)} 題"})
                n_sa += 1
            if (n_mc, n_sa) != (15, 5):
                bad(f"題數 {n_mc} 單選／{n_sa} 問答（應為 15／5）")
    ids = [q["id"] for q in qs]
    for i in {i for i in ids if ids.count(i) > 1}:
        errs.append(f"CPC：{i} 重複")
    return qs
