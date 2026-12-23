#!/usr/bin/env python3
"""用 headless Chromium 實際操作網站：密碼鎖、作答、解析、多選、是非、切換題庫、錯題／標記模式、跨裝置同步、手機版。
網站經 Playwright 攔截以 https://drill.test/ 提供（不需要開本機伺服器）。
用法：python3 scripts/smoke_test.py [截圖資料夾] [--sync http://localhost:8787]
  --part main|overview|mobile：只跑其中一段（三段可以平行跑）；不給就全部跑
  --sync：同時測兩台裝置同步（先在 sync-worker/ 跑 npx wrangler dev --local --port 8787）"""
import json, sys, time, pathlib, mimetypes, secrets
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
args = [a for a in sys.argv[1:]]
sync_url = args[args.index("--sync") + 1] if "--sync" in args else ""
if sync_url: del args[args.index("--sync"):args.index("--sync") + 2]
part = args[args.index("--part") + 1] if "--part" in args else "all"   # main / overview / mobile：三段互不相依，可以同時跑
if "--part" in args: del args[args.index("--part"):args.index("--part") + 2]
subj = "急診"
out = pathlib.Path(args[0] if args else "/tmp")
PW = json.loads((ROOT / "scripts" / "secrets.json").read_text())["password"]
url = "https://drill.test/index.html"
TEST_CODE = "TEST-" + secrets.token_hex(6).upper()
fails = []
print("測試同步碼", TEST_CODE)
def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: fails.append(msg)

sys.path.insert(0, str(ROOT / "scripts")); import stamp
check(stamp.stamped() == (ROOT / "index.html").read_text(encoding="utf-8"), "index.html 的 css/js 版本號是最新的（不是的話先跑 python3 scripts/stamp.py）")

def serve(route):
    path = ROOT / route.request.url.split("drill.test/", 1)[1].split("#")[0].split("?")[0]
    if path.is_file() and ROOT in path.resolve().parents:
        route.fulfill(body=path.read_bytes(), content_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream")
    else:
        route.fulfill(status=404, body="")

def new_ctx(b, **kw):
    ctx = b.new_context(**kw)
    ctx.route("https://drill.test/**", serve)
    # Google 字型是外部資源：網路抖動會出現 ERR_CONNECTION_RESET，和網站本身無關 → 測試時回空內容
    ctx.route(lambda u: "fonts.googleapis.com" in u or "fonts.gstatic.com" in u, lambda r: r.fulfill(status=200, body=""))
    # 測試用自己的隨機同步碼，不會動到真正的紀錄；沒給 --sync 時完全不連同步伺服器
    if sync_url:   # 公開網頁不能直接連 localhost（Chrome Private Network Access），用 https://sync.test 轉送
        ctx.route("https://sync.test/**", lambda r: r.fulfill(response=r.fetch(url=r.request.url.replace("https://sync.test", sync_url))))
    ctx.add_init_script(f"window.DRILL_CONFIG={{syncUrl:{json.dumps('https://sync.test' if sync_url else '')},syncCode:{json.dumps(TEST_CODE)}}}")
    return ctx

def unlock(pg, target=url):
    pg.goto(target)
    pg.fill("#gatePw", PW); pg.click("#gateBtn")
    pg.wait_for_selector("body:not(.locked)", timeout=15000)

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = new_ctx(b, viewport={"width": 1280, "height": 900})
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
    if part in ("all", "main"):
        # 密碼鎖
        pg.goto(url)
        check(pg.is_visible("#gate") and not pg.is_visible(".layout"), "未解鎖時只看到密碼框")
        pg.fill("#gatePw", "wrong-password"); pg.click("#gateBtn")
        pg.wait_for_function("document.querySelector('#gateMsg').textContent.includes('密碼不對')", timeout=15000)
        check(True, "錯誤密碼顯示提示、不解鎖")
        pg.fill("#gatePw", PW); pg.click("#gateBtn")
        pg.wait_for_selector("body:not(.locked)", timeout=15000)
        check(pg.evaluate("QUESTIONS.length") > 0, "正確密碼解鎖題庫")
        pg.reload(); pg.wait_for_selector("body:not(.locked)", timeout=5000)
        check(True, "重新整理後不用再輸入密碼")
        check(pg.evaluate("document.body.dataset.subject") == "急診", "第一次打開預設急診考古")
        check(pg.locator("#subjectSeg button").all_text_contents() == ["急診考古", "內科考古", "CPC"]
              and pg.evaluate('[...new Set(QUESTIONS.map(q=>q.subject))].sort().join()') == ",".join(sorted(["急診", "內科", "CPC"])),
              "麻醉、放射、Anki、生死學、眼科已下架（按鈕與題目都沒有）")
        check(not pg.is_visible("#bankSeg") and not pg.is_visible("#aneSeg") and not pg.is_visible("#aiNote"), "急診：沒有題庫／分類切換、沒有 A社說明")
        # 急診考古：同一題在多屆出現只收一次，選任何一屆都會出
        nE = pg.evaluate('QUESTIONS.filter(q=>q.subject==="急診").length')
        per = pg.evaluate('(()=>{const m={};QUESTIONS.filter(q=>q.subject==="急診").forEach(q=>q.papers.forEach(p=>m[p.code]=(m[p.code]||0)+1));return m})()')
        chips = pg.eval_on_selector_all("#lectureChips .chip", "bs => bs.map(b => [b.textContent.split(' ')[0], +b.querySelector('small').textContent])")
        check(dict(chips) == per and [c for c, _ in chips][:5] == ["B11", "B10", "B09", "B05", "B02"], f"急診：各屆題數正確、新的屆在前 {chips}")
        check(f"/ {nE} " in pg.text_content("#progress"), f"急診：全選 {nE} 題，重複題不會重複出")
        pg.check('input[value="order"]')
        for code, n in per.items():
            pg.click("#noLectures"); pg.click(f'#lectureChips .chip[title^="{code} "]'); pg.click("#startBtn")
            first = pg.evaluate(f'Math.min(...QUESTIONS.filter(q=>q.papers).flatMap(q=>q.papers).filter(p=>p.code==="{code}").map(p=>p.num))')
            check(f"/ {n} " in pg.text_content("#progress") and f"{code} 第 {first} 題" in pg.text_content(".lec"), f"急診：只選 {code} → {n} 題，從第 {first} 題開始")
        pg.click("#noLectures"); pg.click('#lectureChips .chip[title^="B11 "]'); pg.click("#startBtn")
        ok = pg.evaluate('(()=>{const q=QUESTIONS.find(q=>q.papers&&q.papers.some(p=>p.code==="B11"&&p.num===1));return "ABCDEF".indexOf(q.answer)+1})()')
        pg.keyboard.press(str(ok))
        check(pg.text_content(".verdict") == "答對" and "B11 第 1 題" in pg.text_content(".src") and len(pg.text_content(".explain")) > 10, "急診：B11 第 1 題答對，有詳解與來源")
        for _ in range(4):                       # 第 5 題：詳解下方有 AHA 生命之鏈圖
            pg.keyboard.press("Enter"); pg.keyboard.press("1")
        pg.wait_for_function('[...document.querySelectorAll("img.eimg")].length===2 && [...document.querySelectorAll("img.eimg")].every(i=>i.naturalWidth>300)', timeout=15000)
        check("B11 第 5 題" in pg.text_content(".lec") and pg.text_content(".verdict") == "答對", "急診：B11 第 5 題詳解附圖解密後正常顯示")
        pg.screenshot(path=f"{out}/er-explain.png", full_page=True)
        # 問答題字卡：翻面 → 自評
        card = pg.evaluate('(()=>{const q=QUESTIONS.find(q=>q.subject==="急診"&&q.type==="字卡");return [q.papers[0].code, q.stem.replace(/<[^>]+>/g,"").slice(0,8)]})()')
        pg.click("#noLectures"); pg.click(f'#lectureChips .chip[title^="{card[0]} "]'); pg.click("#startBtn")
        for _ in range(60):
            if pg.query_selector("#flipBtn"): break
            pg.keyboard.press("1")
            if pg.query_selector("#submitBtn"): pg.click("#submitBtn")
            pg.keyboard.press("Enter")
        check(pg.is_visible("#flipBtn") and card[1] in pg.text_content(".stem") and pg.query_selector(".reveal") is None, "字卡：翻面前只看到題目")
        pg.keyboard.press(" ")
        back = pg.inner_html(".fc-back")
        check(pg.is_visible("#okBtn") and "&lt;b" not in back and ("<b>" in back or "<br>" in back), "字卡：空白鍵翻面，粗體／換行正常顯示")
        check(pg.locator(".rate button").all_text_contents() == ["下一題", "記得", "不記得"]
              and pg.evaluate("document.activeElement.id") == "cardNext", "字卡：按鈕順序 下一題／記得／不記得，焦點在下一題")
        pg.keyboard.press("2")
        check("不記得" in pg.text_content(".verdict"), "字卡：按 2 記為不記得")
        pg.click("#startBtn")
        for _ in range(60):
            if pg.query_selector("#flipBtn"): break
            pg.click("#nextBtn")
        pg.keyboard.press("Enter"); pg.click("#okBtn")
        check(pg.text_content(".verdict") == "記得", "字卡：Enter 翻面、按「記得」")
        pg.click("#startBtn")
        for _ in range(60):
            if pg.query_selector("#flipBtn"): break
            pg.click("#nextBtn")
        before = pg.text_content("#progress")
        pg.click("#flipBtn"); pg.keyboard.press("Enter")
        check(pg.text_content("#progress") != before or "做完了" in pg.text_content("#card"), "字卡：翻面後按 Enter 直接往下")
        last = pg.evaluate("Object.entries(JSON.parse(localStorage.getItem('drill-v1')).rec).filter(([k])=>QUESTIONS.find(q=>q.id===k&&q.type==='字卡')).map(([k,v])=>[v.n,v.ok,v.last])")
        check(last == [[3, 1, False]], f"字卡：三次自評寫入紀錄，沒按的當作不記得 {last}")
        pg.click("#allLectures")
        # 內科考古：21 份卷、圖片加密後在瀏覽器解密
        pg.click('#subjectSeg button[data-v="內科"]')
        check(pg.locator(".chip-group").all_text_contents() == ["B05", "B06", "B07", "B08", "B09", "B10"] and pg.locator("#lectureChips .chip").count() == 21,
              "內科：21 份卷依 B05–B10 分組")
        pg.click("#noLectures"); pg.click('#lectureChips .chip[title^="B05A"]'); pg.check('input[value="order"]'); pg.click("#startBtn")
        pg.wait_for_function("document.querySelector('.qimg') && document.querySelector('.qimg').naturalWidth > 100", timeout=15000)
        check("第 1 / 50 題" in pg.text_content("#progress"), "內科：B05A 第 1 題的加密心電圖解密顯示")
        pg.evaluate("scrollTo(0, 250)"); y0 = pg.evaluate("scrollY")
        pg.keyboard.press("1")
        check(pg.evaluate("!!document.querySelector('.qimg:not([data-enc])[src^=\"blob:\"]')") and pg.query_selector(".reveal") is not None,
              "內科：作答後重畫，已解密的圖直接沿用（不會先消失再出現）")
        pg.wait_for_timeout(300)
        check(pg.evaluate("scrollY") == y0, f"作答後畫面不會自己捲動（{y0} → {pg.evaluate('scrollY')}）")
        pg.keyboard.press("Enter")
        for _ in range(6):
            pg.keyboard.press("1"); pg.keyboard.press("Enter")
        check(pg.locator(".opt").count() == 4 and "(4) HBsAg" in pg.text_content(".stem"), "內科：「敘述＋組合選項」題拆回 4 個選項、敘述併入題幹")
        pg.click("#noLectures"); pg.click('#lectureChips .chip[title^="B07E"]'); pg.click("#startBtn")
        for _ in range(34):
            pg.keyboard.press("1"); pg.keyboard.press("Enter")
        pg.keyboard.press("4")
        check("combo test" in pg.text_content(".stem") and pg.text_content(".verdict") == "答對", "內科：詳解標 A/D 的題選 D 也算對")
        pg.click("#allLectures")
        # CPC 三方出題：7 堂、每堂 3 位出題者 × (15 單選 + 5 問答字卡)
        pg.click('#subjectSeg button[data-v="CPC"]')
        chips = pg.locator("#lectureChips .chip").all_text_contents()
        check(len(chips) == 7 and all(c.startswith("CPC15") for c in chips) and pg.locator(".chip-group").count() == 0
              and pg.text_content("#chipLegend") == "堂次" and not pg.is_visible("#bankSeg"), f"CPC：7 堂、不分組、沒有題庫切換 {chips[:2]}")
        nC = pg.evaluate('QUESTIONS.filter(q=>q.subject==="CPC").length')
        nCard = pg.evaluate('QUESTIONS.filter(q=>q.subject==="CPC"&&q.type==="字卡").length')
        check(nC == 420 and nCard == 105, f"CPC：共 {nC} 題，其中問答字卡 {nCard}")
        pg.click("#noLectures"); pg.click('#lectureChips .chip[title^="CPC1570"]'); pg.check('input[value="order"]'); pg.click("#startBtn")
        check("/ 60 " in pg.text_content("#progress") and "CPC1570" in pg.text_content(".lec") and "出題" in pg.text_content(".meta"),
              "CPC：只選 CPC1570 → 60 題，題目上方顯示堂次與出題者")
        pg.keyboard.press("1")
        check(pg.query_selector(".reveal") is not None and "CPC1570｜" in pg.text_content(".src"), "CPC：作答後顯示解析與來源")
        pg.click("#allLectures")
        pg.click('#subjectSeg button[data-v="急診"]')
        pg.check('input[value="random"]')
        # 找一個有題的題庫做作答流程
        subj = "急診"
        pg.click(f'#subjectSeg button[data-v="{subj}"]')
        pg.check('input[value="order"]'); pg.click("#startBtn")
        seen = set(); wrong_once = False
        for i in range(pg.evaluate("document.querySelector('#progress').textContent.match(/\\/ (\\d+)/)[1]")
                        and int(pg.text_content("#progress").split("/ ")[1].split(" ")[0])):
            qid_meta = pg.text_content(".meta")
            typ = "是非" if pg.query_selector(".tf") else ("多選" if pg.query_selector("#submitBtn") else "單選")
            ans = pg.evaluate("""() => { const t=document.querySelector('#progress').textContent; return null }""")
            if typ in seen and i > 6:
                pg.click("#nextBtn"); continue
            if typ == "多選":
                pg.click(".opt >> nth=0"); pg.click(".opt >> nth=1")
                check(pg.get_attribute(".opt >> nth=0", "aria-pressed") == "true", "多選：點選後保持選取、未立即判定")
                check(not pg.query_selector(".reveal"), "多選：送出前不顯示解析")
                pg.click("#submitBtn")
            elif typ == "是非":
                pg.keyboard.press("o")
            else:
                pg.keyboard.press("1")
            check(pg.query_selector(".reveal") is not None, f"{typ}：作答後顯示解析")
            check(pg.query_selector(".is-right") is not None, f"{typ}：標出正確選項")
            v = pg.text_content(".verdict")
            if "答錯" in v:
                wrong_once = True
                check(pg.query_selector(".is-wrong, .is-missed") is not None, f"{typ}：答錯時標出選錯或漏選的選項")
            seen.add(typ)
            pg.keyboard.press("Enter")
        check({"單選"} <= seen, f"測到題型 {seen}")
        check("做完了" in pg.text_content("#card"), "全部做完顯示結算")
        pg.click("#againBtn")
        # 錯題模式
        pg.check('input[value="wrong"]'); pg.click("#startBtn")
        if wrong_once:
            check("/" in pg.text_content("#progress"), "錯題模式有題")
        # 標記
        pg.check('input[name="status"][value="all"]'); pg.check('input[value="order"]'); pg.click("#startBtn"); pg.click("#starBtn")
        check(pg.text_content("#starBtn") == "已標記", "標記按鈕")
        pg.check('input[value="star"]'); pg.click("#startBtn")
        check("第 1 / 1 題" in pg.text_content("#progress"), "標記模式只出 1 題")
        check(pg.query_selector("#hideBtn") is None and pg.query_selector('input[value="hidden"]') is None and "先隱藏" not in pg.text_content("body"),
              "「先隱藏」功能已移除")
        # 舊裝置記著已下架的科目 → 打開時改到急診
        old = new_ctx(b).new_page()
        old.add_init_script("localStorage.getItem('drill-v1') || localStorage.setItem('drill-v1', JSON.stringify({prefs: {subject: '麻醉', bank: '考古', aneBy: '堂次'}}))")
        unlock(old)
        check(old.evaluate("document.body.dataset.subject") == "急診" and "/" in old.text_content("#progress"), "舊裝置記著已下架的麻醉 → 自動改成急診考古")
        old.context.unroute_all(behavior='ignoreErrors')   # 同步請求可能還在路上，先撤掉轉送再關
        old.context.close()
        # 重新整理後紀錄還在
        pg.reload()
        pg.wait_for_selector("body:not(.locked)")
        check(pg.evaluate("Object.keys(JSON.parse(localStorage.getItem('drill-v1')).rec).length") > 0, "重新整理後作答紀錄仍在")
        check(pg.evaluate("Object.values(JSON.parse(localStorage.getItem('drill-v1')).star).filter(s=>s.on).length") == 1, "標記存成新格式 {on,t}")
        pg.screenshot(path=str(out / "desktop.png"), full_page=True)
        if sync_url:
            A, B = pg, new_ctx(b, viewport={"width": 1024, "height": 1366}).new_page()   # B 當平板
            B.on("pageerror", lambda e: errs.append(str(e)))
            synced = "document.querySelector('#syncState').textContent.startsWith('已同步')"
            recs = "Object.keys(JSON.parse(localStorage.getItem('drill-v1')).rec).length"
            A.click("#syncBox summary"); A.click("#syncNow"); A.wait_for_function(synced, timeout=10000)
            a_done = A.evaluate(recs)
            unlock(B)   # 只輸入密碼，不用設定同步碼
            B.wait_for_function(f"{synced} && {recs} === {a_done}", timeout=10000)
            check(a_done > 0, f"平板只輸入密碼就自動拿到同樣的作答紀錄（{a_done} 題）")
            B.click(f'#subjectSeg button[data-v="{subj}"]')
            B.check('input[value="order"]'); B.click("#startBtn")
            B.click(".opt >> nth=0")
            if B.query_selector("#submitBtn"): B.click("#submitBtn")
            B.click("#nextBtn"); B.click("#starBtn")
            B.click("#nextBtn"); b_now = B.text_content("#progress") + B.text_content(".stem")
            B.click(".opt >> nth=1")
            if B.query_selector("#submitBtn"): B.click("#submitBtn")
            B.wait_for_timeout(2500); B.wait_for_function(synced, timeout=10000)
            check(B.text_content("#progress") + B.text_content(".stem") == b_now and B.query_selector(".reveal") is not None,
                  "作答後等自動同步，仍停在這題看詳解")
            a_now = A.text_content("#progress") + A.text_content(".stem")
            A.evaluate("document.dispatchEvent(new Event('visibilitychange'))")   # 模擬切回電腦的分頁
            A.wait_for_function("Object.values(JSON.parse(localStorage.getItem('drill-v1')).star).filter(s=>s.on).length === 2", timeout=10000)
            check(A.text_content("#progress") + A.text_content(".stem") == a_now, "切回分頁同步後停在原本那題")
            check(True, "平板新加的標記在切回電腦分頁時同步回來")
            A.click("#resetBtn"); A.click("#resetBtn")
            A.wait_for_timeout(500); A.wait_for_function(synced, timeout=10000)
            B.click("#syncBox summary"); B.click("#syncNow")
            B.wait_for_function(f"{recs} === 0", timeout=10000)
            check(True, "電腦清除紀錄後，平板同步也清空")
            bad = new_ctx(b).new_page()
            bad.route("https://sync.test/**", lambda r: r.abort())
            unlock(bad)
            bad.wait_for_function("document.querySelector('#syncState').textContent === '未同步'", timeout=10000)
            check("連不到同步伺服器" in bad.text_content("#syncMsg"), "伺服器連不上時顯示離線提示")
    if part in ("all", "overview"):
        pg = new_ctx(b, viewport={"width": 1280, "height": 900}).new_page()
        pg.on("pageerror", lambda e: errs.append(str(e)))
        # 看答案（算答錯）＋總覽模式
        recOf = "(id)=>JSON.parse(localStorage.getItem('drill-v1')).rec[id]"
        unlock(pg)
        pg.click('#subjectSeg button[data-v="CPC"]'); pg.check('input[name="qtype"][value="choice"]'); pg.check('input[value="order"]')
        pg.click("#startBtn"); pg.click("#peekBtn")
        check("看了答案，算答錯" in pg.text_content(".verdict") and pg.locator("#card .is-right").count() == 1, "一題一題：看答案 → 算答錯並標出正解")
        pg.check('input[name="qtype"][value="all"]')
        pg.click('.brush[data-code="CPC1571"]')
        check("/ 60 " in pg.text_content("#progress") and "CPC1571" in pg.text_content(".lec"), "按堂次練習：刷 CPC1571 → 60 題")
        pg.click('#viewSeg button[data-v="all"]')
        check(pg.locator(".ov").count() == 60 and not pg.is_visible(".nav") and not pg.is_visible("#card"), "總覽：60 題一次列出")
        q3 = pg.evaluate("QUESTIONS.filter(q=>q.code==='CPC1571').slice(0,3).map(q=>[q.id,q.answer])")
        pg.click(f'.ov >> nth=0 >> .opt[data-k="{q3[0][1]}"]')
        pg.click(f'.ov >> nth=1 >> .opt:not([data-k="{q3[1][1]}"]) >> nth=0')
        pg.click('.ov >> nth=2 >> [data-act="peek"]')
        v = [pg.text_content(f".ov >> nth={i} >> .verdict") for i in range(3)]
        check(v[0] == "答對" and v[1].startswith("答錯") and "看了答案，算答錯" in v[2], f"總覽：答對／答錯／看答案 {v}")
        check([pg.evaluate(recOf, q[0])["last"] for q in q3] == [True, False, False], "總覽：紀錄寫入，看答案記為答錯")
        check("已答 3｜對 1" in pg.text_content("#progress"), "總覽：進度更新")
        pg.screenshot(path=str(out / "overview.png"))
        fc = pg.evaluate("[...document.querySelectorAll('.ov')].findIndex(e=>e.querySelector('.meta').textContent.includes('問答'))")
        fid = pg.evaluate("QUESTIONS.find(q=>q.code==='CPC1571'&&q.type==='字卡').id")
        pg.click(f'.ov >> nth={fc} >> [data-act="peek"]'); r1 = pg.evaluate(recOf, fid)
        pg.click(f'.ov >> nth={fc} >> [data-act="fix"]'); r2 = pg.evaluate(recOf, fid)
        check(not r1["last"] and r2["last"] and r1["n"] == r2["n"], "總覽：問答看答案算錯，可改記答對且不多算一次")
        pg.click('#viewSeg button[data-v="one"]')
        check("第 4 / 60 題" in pg.text_content("#progress"), "切回一題一題：停在第一個未答題，作答保留")
        pg.click('#viewSeg button[data-v="all"]')
        pg.check('input[name="qtype"][value="card"]')
        check("（105 題）" in pg.text_content("#startBtn"), "題型選問答：開始鍵顯示 105 題")
        pg.check('input[name="qtype"][value="all"]')
        pg.click('#subjectSeg button[data-v="內科"]')
        check(pg.locator(".ov").count() == 833, "總覽：內科 833 題")
        pg.locator(".ov img[data-enc]").first.scroll_into_view_if_needed()
        pg.wait_for_function("[...document.querySelectorAll('.ov img')].some(i=>i.naturalWidth>100)", timeout=15000)
        n_img, n_wait = pg.locator(".ov img").count(), pg.locator(".ov img:not([src])").count()
        check(n_wait > n_img / 2, f"總覽：圖片捲到附近才載入（{n_img} 張裡 {n_wait} 張還沒載）")
        ms = pg.evaluate("[...document.querySelectorAll('.ov')].findIndex(e=>e.querySelector('[data-act=submit]'))")
        if ms >= 0:
            pg.click(f".ov >> nth={ms} >> .opt >> nth=0"); pg.click(f".ov >> nth={ms} >> .opt >> nth=1")
            check(pg.locator(f".ov >> nth={ms} >> .reveal").count() == 0, "總覽：多選送出前不判定")
            pg.click(f'.ov >> nth={ms} >> [data-act="submit"]')
            check(pg.locator(f".ov >> nth={ms} >> .reveal").count() == 1, "總覽：多選送出後顯示解析")
    if part in ("all", "mobile"):
        m = new_ctx(b, viewport={"width": 390, "height": 844}, is_mobile=True).new_page()
        unlock(m)
        m.click(f'#subjectSeg button[data-v="{subj}"]')
        m.click("#filters summary"); m.check('input[name="qtype"][value="choice"]'); m.click("#startBtn")
        m.click(".opt >> nth=0")
        if m.query_selector("#submitBtn"): m.click("#submitBtn")
        m.screenshot(path=str(out / "mobile.png"), full_page=True)
        check(m.evaluate("document.documentElement.scrollWidth <= 392"), "手機版沒有橫向捲動")
        m.click('#viewSeg button[data-v="all"]'); m.click('#filters summary'); m.screenshot(path=str(out / "mobile-overview.png"))
        check(m.evaluate("document.documentElement.scrollWidth <= 392"), "手機版總覽沒有橫向捲動")
    check(not errs, f"沒有 JS 錯誤 {errs}")
    b.close()
print("全部通過" if not fails else f"{len(fails)} 項失敗")
sys.exit(1 if fails else 0)
