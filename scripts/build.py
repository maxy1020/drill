#!/usr/bin/env python3
"""解析 題庫/**/*.md，檢查格式，加密後輸出 data/questions.enc.js。

題目以密碼加密（PBKDF2-SHA256 → AES-256-GCM），公開的 GitHub repo 裡只有密文；
網頁輸入密碼後在瀏覽器解密。密碼、鹽、同步 token、同步碼（只有一個使用者，所有裝置共用）存在 scripts/secrets.json（不進 git），
第一次執行會自動產生。換密碼：改 secrets.json 的 password 再跑一次。

用法：
  python3 scripts/build.py                 # 檢查全部並輸出
  python3 scripts/build.py --check FILE…   # 只檢查指定檔案，不輸出
"""
import base64, hashlib, json, os, re, secrets, sys, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
BANK = ROOT / "題庫"
OUT = ROOT / "data" / "questions.enc.js"
SECRETS = ROOT / "scripts" / "secrets.json"
ANKI = ROOT.parent / "anki複習" / "匯入Anki" / "全部.txt"   # Anki 三科字卡（A社 生成），check_and_build.py 的輸出
ITER = 310000
RAW = ROOT.parent / "anki複習" / "_考古方向"   # _raw_SD.txt / _raw_RAD.txt：考古原文，用來抓「共筆題抄考古」
GRAM, COPY_RATIO = 12, 0.5
OPH_DIR = ROOT.parent.parent / "門診急診" / "眼科"           # 眼科考古：以這份 MD 為準
OPH = OPH_DIR / "眼科考古題與詳解整理.md"
IM_EXPORT = ROOT.parent.parent / "內科" / "_export"            # 內科核心考古：Codex 前處理的輸出
ANE_DIR = ROOT.parent / "麻醉學"                                # 麻醉考古：B11 共筆的題目／詳解 PDF，由 ane.py 直接解析
ANE_Q, ANE_A = ANE_DIR / "B11麻醉考古題目.pdf", ANE_DIR / "B11麻醉考古詳解.pdf"
RAD_DIR = ROOT.parent / "放射線學（上）"                         # 放射「舊考古」（各老師舊題）：同一種 B11 共筆 PDF，也由 ane.py 解析
RAD_Q, RAD_A = RAD_DIR / "B11放射考古題目.pdf", RAD_DIR / "B11放射考古詳解.pdf"
IMG_OUT = ROOT / "data" / "img"                                 # 加密後的題目附圖（每張一個 .bin）
RAD_IMG_DIR = BANK / "圖" / "RAD"                                 # 放射考古原卷截圖（原始檔不進 repo）
ER_MD = ROOT.parent.parent / "門診急診" / "急診" / "題目" / "急診考古彙整.md"   # 急診考古：以這份 MD 為準（er.py 解析）
CPC_MD = ROOT.parent / "cpc" / "CPC考點整理" / "CPC1570-1576_三方出題題庫.md"   # CPC 三方出題（cpc.py 解析）
# 已考完、不再放上網站的科目（題庫原始檔與解析程式都保留，從這裡拿掉就會恢復）。Anki 字卡依牌組科目一起拿掉（牌組名稱是「麻醉學」）。
RETIRED = {"生死學", "眼科", "麻醉", "麻醉學", "放射線學上"}

TYPES = {"單選", "多選", "是非"}
SUBJECTS = {"生死學", "放射線學上"}
ANE_UNITS = {   # 麻醉學 115 學年課表的 15 堂；每題屬於哪一堂在 題庫/麻醉堂次.tsv
    "L01": "麻醉學導論（林至芃）", "L02": "麻醉前評估與麻醉計畫（葉惠敏）", "L03": "呼吸道處理（詹光政）",
    "L04": "監測麻醉深度與神經肌肉阻斷（王憶嘉）", "L05": "麻醉藥物簡介（林佩玲）", "L06": "麻醉解剖與區域麻醉（王曼玲）",
    "L07": "侵入性血行動力學監測（黃啟祥）", "L08": "麻醉後照護與常見併發症（莊岳勳）", "L09": "休克的臨床處理原則（林文瑛）",
    "L10": "手術室外之鎮靜／麻醉（洪明輝）", "L11": "麻醉及止痛對呼吸生理的影響（韓吟宜）", "L12": "產科麻醉導論（吳峻宇）",
    "L13": "術後加速康復療程 ERAS（賴芝潤）", "L14": "疼痛醫學導論（周韋翰）", "L15": "外科重症照護（趙安怡）",
    "L99": "其他（15 堂都沒教）",
}


def add_ane_units(qs, errs):
    path = ROOT / "題庫" / "麻醉堂次.tsv"
    rows = [l.split("\t") for l in path.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    unit = {r[0]: r[1] for r in rows}
    if len(unit) != len(rows):
        errs.append("麻醉堂次.tsv：題號重複")
    for q in qs:
        u = unit.pop(q["id"], None)
        if u not in ANE_UNITS:
            errs.append(f"{q['id']}：麻醉堂次.tsv 沒有這題或代碼不對（{u}）")
            continue
        q["unit"], q["unitName"] = u, f"{u} {ANE_UNITS[u]}"
    for i in unit:
        errs.append(f"麻醉堂次.tsv：{i} 不在考古題裡")


REQUIRED = ["題型", "科目", "堂次", "出處", "重複", "答案"]
CODE_RE = re.compile(r"^(SD|RAD|ANE)(\d\d)\b")
OPT_RE = re.compile(r"^\(([A-F])\)\s*(.+)$")
META_RE = re.compile(r"^([^\s：]{1,4})：(.*)$")
RAD_IMAGE_RE = re.compile(r"^(B\d\d)-(單選|多選|是非)-(\d+)(-\d+)?\.png$")
RAD_TYPE_SLUG = {"單選": "single", "多選": "multi", "是非": "tf"}


def rad_image_name(filename):
    """原始 PNG 可用中文題型；加密檔名需符合 app.js 的 ASCII imgTags 檢查。"""
    m = RAD_IMAGE_RE.fullmatch(filename)
    if not m:
        return None
    return f"rad-{m[1]}-{RAD_TYPE_SLUG[m[2]]}-{m[3]}{m[4] or ''}"


def norm(s):
    return re.sub(r"[\s\W_]+", "", s.lower())


_grams = {}
def copy_ratio(text, prefix):
    if prefix not in _grams:
        p = RAW / f"_raw_{prefix}.txt"
        t = norm(p.read_text(encoding="utf-8")) if p.exists() else ""
        _grams[prefix] = {t[i:i + GRAM] for i in range(len(t) - GRAM + 1)}
    g, f = _grams[prefix], norm(text)
    if len(f) < GRAM:
        return 0.0
    cov = [False] * len(f)
    for i in range(len(f) - GRAM + 1):
        if f[i:i + GRAM] in g:
            cov[i:i + GRAM] = [True] * GRAM
    return sum(cov) / len(f)


def parse_file(path):
    text = path.read_text(encoding="utf-8")
    bank = path.parent.name  # 考古 / 共筆
    blocks = re.split(r"^## ", text, flags=re.M)[1:]
    qs, errs, warns, imgs = [], [], [], {}
    for b in blocks:
        lines = b.rstrip().split("\n")
        qid = lines[0].strip()
        where = f"{path.name} {qid}"
        meta, i = {}, 1
        while i < len(lines) and lines[i].strip():
            m = META_RE.match(lines[i].strip())
            if not m:
                errs.append(f"{where}: 中繼欄位格式錯誤：{lines[i][:40]}")
                break
            meta[m.group(1)] = m.group(2).strip()
            i += 1
        rest = lines[i:]
        stem, opts, expl, src = [], [], [], ""
        mode = "stem"
        for l in rest:
            s = l.strip()
            if s.startswith("解析："):
                mode = "expl"
                expl.append(s[3:].strip())
                continue
            if s.startswith("來源："):
                src = s[3:].strip()
                mode = "done"
                continue
            if mode in ("stem", "opts"):
                m = OPT_RE.match(s)
                if m:
                    mode = "opts"
                    opts.append({"k": m.group(1), "t": m.group(2).strip()})
                elif s:
                    if mode == "opts":
                        opts[-1]["t"] += " " + s
                    else:
                        stem.append(s)
            elif mode == "expl" and s:
                expl.append(s)
            elif mode == "done" and s:
                errs.append(f"{where}: 來源後還有文字：{s[:30]}")
        for k in REQUIRED:
            if not meta.get(k):
                errs.append(f"{where}: 缺欄位 {k}")
        t, ans = meta.get("題型", ""), meta.get("答案", "").replace(" ", "")
        if t and t not in TYPES:
            errs.append(f"{where}: 題型應為 單選/多選/是非，得到 {t}")
        if meta.get("科目") and meta["科目"] not in SUBJECTS:
            errs.append(f"{where}: 科目錯誤 {meta['科目']}")
        cm = CODE_RE.match(meta.get("堂次", ""))
        if not cm:
            errs.append(f"{where}: 堂次缺 CODE")
        if not stem:
            errs.append(f"{where}: 題幹空白")
        if not expl or not "".join(expl):
            errs.append(f"{where}: 缺解析")
        if not src:
            errs.append(f"{where}: 缺來源")
        if not re.fullmatch(r"\d+", meta.get("重複", "")):
            errs.append(f"{where}: 重複應為整數")
        if bank == "共筆" and not meta.get("方向"):
            errs.append(f"{where}: 共筆題缺 方向")
        qimgs = []
        if "附圖" in meta:
            if bank != "考古" or meta.get("科目") != "放射線學上":
                errs.append(f"{where}: 附圖只供放射考古題使用")
            filenames = [s.strip() for s in meta["附圖"].split("、")]
            if not all(filenames):
                errs.append(f"{where}: 附圖檔名不可為空")
            for filename in filter(None, filenames):
                name = rad_image_name(filename)
                if not name:
                    errs.append(f"{where}: 附圖檔名格式錯誤：{filename}")
                    continue
                m = RAD_IMAGE_RE.fullmatch(filename)
                if meta.get("出處") != f"{m[1]} {m[2]} {int(m[3])}":
                    errs.append(f"{where}: 附圖 {filename} 與出處不符")
                image_path = RAD_IMG_DIR / filename
                if not image_path.is_file():
                    errs.append(f"{where}: 附圖檔案不存在：{image_path}")
                if name in imgs and imgs[name] != image_path:
                    errs.append(f"{where}: 附圖加密名稱重複：{name}")
                imgs[name] = image_path
                qimgs.append(name)
            if len(set(qimgs)) != len(qimgs):
                errs.append(f"{where}: 附圖檔名重複")
        if bank == "共筆" and cm and stem:
            r = copy_ratio("".join(stem), cm.group(1))
            if r >= COPY_RATIO:
                warns.append(f"{where}: 題幹 {r:.0%} 與考古原文重疊，請換角度重寫")
        keys = [o["k"] for o in opts]
        if t == "是非":
            if opts:
                errs.append(f"{where}: 是非題不應有選項")
            if ans not in ("O", "X"):
                errs.append(f"{where}: 是非題答案應為 O/X，得到 {ans}")
        elif t in ("單選", "多選"):
            if len(opts) < 2:
                errs.append(f"{where}: 選項少於 2 個")
            if keys != [chr(65 + j) for j in range(len(keys))]:
                errs.append(f"{where}: 選項字母不連續 {keys}")
            if not ans or any(c not in keys for c in ans):
                errs.append(f"{where}: 答案 {ans} 不在選項 {keys}")
            if t == "單選" and len(ans) != 1:
                errs.append(f"{where}: 單選答案應只有一個字母")
            if t == "多選" and len(ans) < 1:
                errs.append(f"{where}: 多選缺答案")
        q = {
            "id": qid, "bank": bank, "type": t, "subject": meta.get("科目", ""),
            "lecture": meta.get("堂次", ""), "code": cm.group(0) if cm else "",
            "origin": meta.get("出處", ""), "repeat": int(meta.get("重複", "0") or 0)
            if meta.get("重複", "").isdigit() else 0,
            "direction": meta.get("方向", ""), "answer": ans,
            "stem": "\n".join(stem), "options": opts,
            "explain": "\n".join(expl), "source": src,
        }
        if qimgs:
            q["imgs"] = qimgs
        qs.append(q)
    return qs, errs, warns, imgs


def new_sync_code():
    a = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    return "-".join("".join(secrets.choice(a) for _ in range(4)) for _ in range(4))


def parse_anki(path):
    """Anki 匯入檔（front\tback\ttags\tdeck）→ 字卡題目。ID 由正面文字算出，Anki 檔重新產生也不會變。"""
    qs, errs, seen = [], [], set()
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        f = line.split("\t")
        if len(f) != 4:
            errs.append(f"{path.name}:{n}: 欄位數 {len(f)} ≠ 4")
            continue
        front, back, tags, deck = f
        parts = deck.split("::")
        cm = CODE_RE.match(parts[-1]) if len(parts) == 3 else None
        if not cm or not front.strip() or not back.strip():
            errs.append(f"{path.name}:{n}: 牌組或正反面格式錯誤：{deck[:40]}")
            continue
        qid = "AK-" + hashlib.sha1(front.encode("utf-8")).hexdigest()[:10]
        if qid in seen:
            errs.append(f"{path.name}:{n}: 正面文字重複：{front[:30]}")
            continue
        seen.add(qid)
        qs.append({
            "id": qid, "bank": "字卡", "type": "字卡", "subject": "Anki", "lecture": parts[-1],
            "code": cm.group(0), "origin": parts[1], "repeat": 0, "direction": "", "answer": "",
            "stem": front, "options": [], "explain": back, "source": "", "tags": tags,
        })
    return qs, errs


def load_secrets():
    if SECRETS.exists():
        sec = json.loads(SECRETS.read_text(encoding="utf-8"))
        if "syncCode" not in sec:   # 舊版 secrets.json 沒有同步碼 → 補上
            sec["syncCode"] = new_sync_code()
            SECRETS.write_text(json.dumps(sec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return sec
    alpha = "abcdefghjkmnpqrstuvwxyz23456789"
    pw = "-".join("".join(secrets.choice(alpha) for _ in range(5)) for _ in range(2))
    sec = {"password": pw, "salt": base64.b64encode(os.urandom(16)).decode(),
           "syncToken": secrets.token_urlsafe(24), "syncCode": new_sync_code()}
    SECRETS.write_text(json.dumps(sec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(SECRETS, 0o600)
    print(f"已產生 {SECRETS}（密碼 {pw}）")
    return sec


def derive_key(sec):
    return hashlib.pbkdf2_hmac("sha256", sec["password"].encode("utf-8"), base64.b64decode(sec["salt"]), ITER, 32)


def encrypt_images(imgs, key):
    """每張圖片 AES-GCM 加密成 data/img/<名稱>.bin（前 12 bytes 是 iv）。
    iv 由內容的 HMAC 決定：同一張圖重跑 build 會得到一模一樣的檔案，git 不會每次都改動 17 MB。"""
    import hmac
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    IMG_OUT.mkdir(parents=True, exist_ok=True)
    keep = set()
    for name, path in imgs.items():
        raw = path.read_bytes()
        iv = hmac.new(key, raw, "sha256").digest()[:12]
        out = IMG_OUT / f"{name}.bin"
        blob = iv + AESGCM(key).encrypt(iv, raw, None)
        if not out.exists() or out.read_bytes() != blob:
            out.write_bytes(blob)
        keep.add(out.name)
    for f in IMG_OUT.glob("*.bin"):          # 不再用到的圖片
        if f.name not in keep:
            f.unlink()
    return sum((IMG_OUT / k).stat().st_size for k in keep)


def encrypt(payload, sec):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt = base64.b64decode(sec["salt"])
    key = derive_key(sec)
    iv = os.urandom(12)
    ct = AESGCM(key).encrypt(iv, json.dumps(payload, ensure_ascii=False).encode("utf-8"), None)
    b = lambda x: base64.b64encode(x).decode()
    return {"v": 1, "iter": ITER, "salt": sec["salt"], "iv": b(iv), "ct": b(ct)}


def main():
    args = sys.argv[1:]
    check_only = "--check" in args
    files = [pathlib.Path(a).resolve() for a in args if not a.startswith("--")]
    if not files:
        files = sorted(f for f in BANK.rglob("*.md") if "圖" not in f.relative_to(BANK).parts)
    allq, allerr, seen, rad_imgs = [], [], {}, {}
    for f in files:
        qs, errs, warns, file_imgs = parse_file(f)
        rad_imgs.update(file_imgs)
        for q in qs:
            if q["id"] in seen:
                errs.append(f"{f.name} {q['id']}: ID 與 {seen[q['id']]} 重複")
            seen[q["id"]] = f.name
        types = {t: sum(q["type"] == t for q in qs) for t in TYPES}
        print(f"[{'ERROR' if errs else ('WARN' if warns else 'OK')}] {f.relative_to(ROOT) if ROOT in f.parents else f}："
              f"{len(qs)} 題 " + " ".join(f"{k}={v}" for k, v in types.items()))
        for e in errs + warns:
            print("    -", e)
        allq += qs
        allerr += errs
    if not check_only:
        if ANKI.exists():
            aq, aerr = parse_anki(ANKI)
            print(f"[{'ERROR' if aerr else 'OK'}] Anki 字卡 {ANKI.name}：{len(aq)} 張")
            for e in aerr:
                print("    -", e)
            allq += aq
            allerr += aerr
        else:
            print(f"[WARN] 找不到 {ANKI}，這次不含 Anki 字卡")
        if "眼科" in RETIRED:
            print("[SKIP] 眼科考古已下架（RETIRED）")
        elif OPH.exists():
            import oph
            oerr = []
            oq = oph.parse(OPH, OPH_DIR / "images", oerr)
            for q in oq:
                if q["id"] in seen:
                    oerr.append(f"{q['id']}: ID 重複")
                seen[q["id"]] = OPH.name
            print(f"[{'ERROR' if oerr else 'OK'}] 眼科考古 {OPH.name}：{len(oq)} 題，"
                  f"{len({q['code'] for q in oq})} 份考卷")
            for e in oerr:
                print("    -", e)
            allq += oq
            allerr += oerr
        else:
            print(f"[WARN] 找不到 {OPH}，這次不含眼科考古")
        im_imgs = {}
        if (IM_EXPORT / "questions.jsonl").exists():
            import im
            ierr = []
            iq, im_imgs, skipped = im.parse(IM_EXPORT, ierr)
            for q in iq:
                if q["id"] in seen:
                    ierr.append(f"{q['id']}: ID 重複")
                seen[q["id"]] = "內科"
            kinds = {t: sum(q["type"] == t for q in iq) for t in ("單選", "多選", "字卡")}
            print(f"[{'ERROR' if ierr else 'OK'}] 內科核心考古：{len(iq)} 題 {kinds}，{len({q['code'] for q in iq})} 份卷，"
                  f"圖片 {len(im_imgs)} 張；略過原檔缺題 {skipped} 題")
            for e in ierr:
                print("    -", e)
            allq += iq
            allerr += ierr
        else:
            print(f"[WARN] 找不到 {IM_EXPORT}，這次不含內科")
        if ER_MD.exists():
            import er
            eerr = []
            eq, er_imgs = er.parse(ER_MD, eerr)
            im_imgs = {**im_imgs, **er_imgs}
            for q in eq:
                if q["id"] in seen:
                    eerr.append(f"{q['id']}: ID 重複")
                seen[q["id"]] = "急診"
            kinds = {t: sum(q["type"] == t for q in eq) for t in ("單選", "多選", "字卡")}
            per = {}
            for q in eq:
                for pp in q["papers"]:
                    per[pp["code"]] = per.get(pp["code"], 0) + 1
            print(f"[{'ERROR' if eerr else 'OK'}] 急診考古：{len(eq)} 題（不重複）{kinds}，各屆題數 {per}")
            for e in eerr:
                print("    -", e)
            allq += eq
            allerr += eerr
        else:
            print(f"[WARN] 找不到 {ER_MD}，這次不含急診考古")
        if CPC_MD.exists():
            import cpc
            cerr = []
            cq = cpc.parse(CPC_MD, cerr)
            for q in cq:
                if q["id"] in seen:
                    cerr.append(f"{q['id']}: ID 重複")
                seen[q["id"]] = "CPC"
            kinds = {t: sum(q["type"] == t for q in cq) for t in ("單選", "字卡")}
            print(f"[{'ERROR' if cerr else 'OK'}] CPC 三方出題：{len(cq)} 題 {kinds}")
            for e in cerr:
                print("    -", e)
            allq += cq
            allerr += cerr
        else:
            print(f"[WARN] 找不到 {CPC_MD}，這次不含 CPC")
        ane_imgs = {}
        if "麻醉" in RETIRED:
            print("[SKIP] 麻醉考古已下架（RETIRED）")
        elif ANE_Q.exists() and ANE_A.exists():
            import ane
            aerr, awarn = [], []
            aq, ane_imgs, skipped = ane.parse(ANE_Q, ANE_A, aerr, awarn)
            add_ane_units(aq, aerr)
            for q in aq:
                if q["id"] in seen:
                    aerr.append(f"{q['id']}: ID 重複")
                seen[q["id"]] = "麻醉"
            kinds = {t: sum(q["type"] == t for q in aq) for t in ("單選", "多選", "字卡")}
            print(f"[{'ERROR' if aerr else ('WARN' if awarn else 'OK')}] 麻醉考古：{len(aq)} 題 {kinds}，"
                  f"{len({q['code'] for q in aq})} 份卷／老師段落，圖片 {len(ane_imgs)} 張；略過原卷缺題 {skipped} 題")
            for e in aerr + awarn:
                print("    -", e)
            allq += aq
            allerr += aerr
            im_imgs = {**im_imgs, **ane_imgs}
        else:
            print(f"[WARN] 找不到 {ANE_Q} 或 {ANE_A}，這次不含麻醉考古")
        if "放射線學上" in RETIRED:
            print("[SKIP] 放射舊考古已下架（RETIRED）")
        elif RAD_Q.exists() and RAD_A.exists():
            import ane
            rerr, rwarn = [], []
            rq, rado_imgs, skipped = ane.parse(RAD_Q, RAD_A, rerr, rwarn, cfg=ane.RAD)
            for q in rq:
                if q["id"] in seen:
                    rerr.append(f"{q['id']}: ID 重複")
                seen[q["id"]] = "放射舊考古"
            kinds = {t: sum(q["type"] == t for q in rq) for t in ("單選", "多選", "是非", "字卡")}
            print(f"[{'ERROR' if rerr else ('WARN' if rwarn else 'OK')}] 放射舊考古（各老師舊題）：{len(rq)} 題 {kinds}，"
                  f"{len({q['code'] for q in rq})} 段，圖片 {len(rado_imgs)} 張；略過原卷缺題 {skipped} 題")
            for e in rerr + rwarn:
                print("    -", e)
            allq += rq
            allerr += rerr
            im_imgs = {**im_imgs, **rado_imgs}
        else:
            print(f"[WARN] 找不到 {RAD_Q} 或 {RAD_A}，這次不含放射舊考古")
        n0 = len(allq)
        allq = [q for q in allq if q["subject"] not in RETIRED and not (q["subject"] == "Anki" and q["origin"] in RETIRED)]
        print(f"[SKIP] 已下架科目 {sorted(RETIRED)}：拿掉 {n0 - len(allq)} 題／張")
    if allerr:
        sys.exit(f"共 {len(allerr)} 個 ERROR")
    if not check_only:
        OUT.parent.mkdir(exist_ok=True)
        sec = load_secrets()
        used = {n for q in allq for k in ("imgs", "eimgs") for n in q.get(k) or []}   # 下架科目的圖不輸出（data/img 裡的舊檔會被清掉）
        all_imgs = {n: p for n, p in {**im_imgs, **rad_imgs}.items() if n in used}
        size = encrypt_images(all_imgs, derive_key(sec))
        print(f"加密圖片 {len(all_imgs)} 張 → {IMG_OUT.relative_to(ROOT)}（{size / 1e6:.1f} MB）")
        enc = encrypt({"questions": allq, "syncToken": sec["syncToken"], "syncCode": sec["syncCode"]}, sec)
        OUT.write_text("window.ENC = " + json.dumps(enc) + ";\n", encoding="utf-8")
        old = ROOT / "data" / "questions.js"   # 舊版明文輸出，避免誤傳上 GitHub
        if old.exists():
            old.unlink()
        by = {}
        for q in allq:
            by.setdefault((q["subject"], q["bank"]), 0)
            by[(q["subject"], q["bank"])] += 1
        print(f"輸出 {OUT}：共 {len(allq)} 題", {f"{s}/{b}": n for (s, b), n in sorted(by.items())})
        import stamp
        stamp.main()


if __name__ == "__main__":
    main()
