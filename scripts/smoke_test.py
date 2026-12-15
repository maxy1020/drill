#!/usr/bin/env python3
"""用 headless Chromium 實際操作網站：密碼鎖、作答、解析、多選、是非、切換題庫、錯題／標記模式、跨裝置同步、手機版。
網站經 Playwright 攔截以 https://drill.test/ 提供（不需要開本機伺服器）。
用法：python3 scripts/smoke_test.py [截圖資料夾] [--sync http://localhost:8787]
  --sync：同時測兩台裝置同步（先在 sync-worker/ 跑 npx wrangler dev --local --port 8787）"""
import json, sys, time, pathlib, mimetypes, secrets
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
args = [a for a in sys.argv[1:]]
sync_url = args[args.index("--sync") + 1] if "--sync" in args else ""
if sync_url: del args[args.index("--sync"):args.index("--sync") + 2]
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
    check(pg.evaluate("document.body.dataset.subject") == "麻醉", "第一次打開預設麻醉考古")
    check(pg.locator("#subjectSeg button").all_text_contents() == ["麻醉考古", "放射線學", "Anki 字卡", "內科考古"]
          and pg.evaluate('!QUESTIONS.some(q=>q.subject==="生死學"||q.subject==="眼科"||q.origin==="生死學")'),
          "生死學、眼科已下架（按鈕與題目都沒有）")
    for subj in ["放射線學上"]:
        for bank in ["考古", "共筆"]:
            pg.click(f'#subjectSeg button[data-v="{subj}"]'); pg.click(f'#bankSeg button[data-v="{bank}"]')
            n = pg.evaluate(f'QUESTIONS.filter(q=>q.subject==="{subj}"&&q.bank==="{bank}").length')
            prog = pg.text_content("#progress")
            if n: check(f"/ {n} 題" in prog, f"{subj}/{bank}：進度顯示 {n} 題（{prog}）")
            else: check("沒有題目" in pg.text_content("#card"), f"{subj}/{bank}：無題時顯示空狀態")
    # Anki 三科字卡：翻面 → 自評
    pg.click('#subjectSeg button[data-v="Anki"]')
    nA = pg.evaluate('QUESTIONS.filter(q=>q.bank==="字卡").length')
    check(not pg.is_visible("#bankSeg") and "A社" in pg.text_content("#aiNote"), "Anki：隱藏題庫切換、顯示 A社生成說明")
    check(f"/ {nA} 張" in pg.text_content("#progress") and nA == 420, f"Anki：進度顯示 {nA} 張")
    check(pg.locator(".chip-group").all_text_contents() == ["放射線學", "麻醉學"], "Anki：堂次依兩科分組（生死學已下架）")
    check(pg.query_selector(".reveal") is None and "A社生成" in pg.text_content(".meta"), "Anki：翻面前只看到正面、標示 A社生成")
    pg.keyboard.press(" ")
    back = pg.inner_html(".fc-back")
    check(pg.is_visible("#okBtn") and "&lt;b" not in back and ("<b>" in back or "<br>" in back), "Anki：空白鍵翻面，答案的粗體／換行正常顯示")
    pg.keyboard.press("2")
    check("不記得" in pg.text_content(".verdict"), "Anki：按 2 記為不記得")
    pg.keyboard.press("Enter"); pg.click("#flipBtn"); pg.click("#okBtn")
    check(pg.text_content(".verdict") == "記得", "Anki：按「記得」")
    pg.keyboard.press("Enter")                     # 下一張
    pg.keyboard.press("Enter")                     # 翻面
    check(pg.is_visible(".fc-back"), "Anki：Enter 翻面")
    check(pg.locator(".rate button").all_text_contents() == ["下一題", "記得", "不記得"]
          and pg.evaluate("document.activeElement.id") == "cardNext", "Anki：翻面後按鈕順序 下一題／記得／不記得，焦點在下一題")
    pg.keyboard.press("Enter")                     # 沒自評直接下一張
    check("第 4 /" in pg.text_content("#progress") and pg.query_selector(".fc-back") is None, "Anki：翻面後再按 Enter 直接到下一張")
    pg.keyboard.press("Enter"); pg.click("#cardNext")   # 翻面後點卡片裡的「下一題」
    check("第 5 /" in pg.text_content("#progress"), "Anki：點卡片裡的「下一題」到下一張")
    ak = pg.evaluate("Object.entries(JSON.parse(localStorage.getItem('drill-v1')).rec).filter(([k])=>k.startsWith('AK-')).map(([k,v])=>v.last)")
    check(sorted(ak) == [False, False, False, True], f"Anki：自評結果寫入紀錄，沒按的當作不記得 {ak}")
    pg.check('input[value="wrong"]'); pg.click("#startBtn")
    check("第 1 / 3 張" in pg.text_content("#progress"), "Anki：只刷錯過的題 → 出現不記得＋沒自評的 3 張")
    for subj, pre in [("麻醉學", "ANE"), ("放射線學", "RAD")]:
        pg.click(f'#subjActions button:has-text("只選{subj}")')
        on = pg.eval_on_selector_all('#lectureChips .chip[aria-pressed="true"]', "bs => bs.map(b => b.title.split(' ')[0])")
        check(on and all(c.startswith(pre) for c in on) and len(on) == pg.evaluate(f"new Set(QUESTIONS.filter(q=>q.bank==='字卡'&&q.code.startsWith('{pre}')).map(q=>q.code)).size"),
              f"Anki：「只選{subj}」只選到 {len(on)} 堂 {pre}")
    pg.click("#allLectures")
    # 麻醉考古：B10–B03 八份卷＋18 段各老師舊題，可全部混在一起
    pg.click('#subjectSeg button[data-v="麻醉"]')
    nM = pg.evaluate('QUESTIONS.filter(q=>q.subject==="麻醉").length')
    # 依堂次（預設）：15 堂＋其他，題數加總等於全部
    units = pg.eval_on_selector_all("#lectureChips .chip", "bs => bs.map(b => [b.title, +b.querySelector('small').textContent])")
    check(pg.is_visible("#aneSeg") and len(units) == 16 and sum(n for _, n in units) == nM and pg.locator(".chip-group").count() == 0
          and pg.text_content("#chipLegend") == "堂次", f"麻醉依堂次：15 堂＋其他，共 {nM} 題")
    pg.click("#noLectures"); pg.click('#lectureChips .chip[title^="L03 "]'); pg.check('input[value="order"]'); pg.click("#startBtn")
    check(f"/ {dict(units)['L03 呼吸道處理（詹光政）']} " in pg.text_content("#progress") and "L03 呼吸道處理" in pg.text_content(".lec")
          and "B10 卷" in pg.text_content("#card .meta"), "麻醉依堂次：只選 L03，題目標出堂次與考卷")
    pg.click("#allLectures"); pg.click("#startBtn")
    check("L01" in pg.text_content(".lec"), "麻醉依堂次：「依堂次順序」從 L01 開始")
    pg.click("#noLectures"); pg.click('#lectureChips .chip[title^="L03 "]')
    pg.click('#aneSeg button[data-v="考卷"]')
    check(pg.locator('#lectureChips .chip[aria-pressed="true"]').count() == 26, "麻醉：切到依考卷，選取範圍各記各的")
    pg.reload(); pg.wait_for_selector("body:not(.locked)", timeout=15000)
    check(pg.get_attribute('#aneSeg button[data-v="考卷"]', "aria-checked") == "true", "麻醉：重新整理後記得分類方式")
    pg.click('#aneSeg button[data-v="堂次"]')
    check(pg.locator('#lectureChips .chip[aria-pressed="true"]').count() == 1, "麻醉：切回依堂次，仍是剛才選的 L03")
    pg.click("#allLectures"); pg.click('#aneSeg button[data-v="考卷"]')
    check(not pg.is_visible("#bankSeg") and pg.query_selector(".ai-note:not([hidden])") is None and "考卷" in pg.text_content("#chipLegend"),
          "麻醉：隱藏題庫切換、沒有 A社說明")
    check(pg.locator(".chip-group").all_text_contents() == ["歷屆考卷", "各老師舊題"] and pg.locator("#lectureChips .chip").count() == 26,
          "麻醉：8 份卷＋18 段老師舊題分兩組")
    pg.check('input[value="order"]'); pg.click("#startBtn")
    check(f"/ {nM} " in pg.text_content("#progress"), f"麻醉：全選時 {nM} 題混在一起")
    pg.click('#subjActions button:has-text("只選各老師舊題")')
    on = pg.eval_on_selector_all('#lectureChips .chip[aria-pressed="true"]', "bs => bs.map(b => b.title)")
    check(len(on) == 18 and all(t.startswith("T") for t in on), "麻醉：「只選各老師舊題」選到 18 段")
    pg.click("#noLectures"); pg.click('#lectureChips .chip[title="B10 卷"]'); pg.click("#startBtn")
    check("第 1 / 40 張" in pg.text_content("#progress") and pg.is_visible("#flipBtn") and "與醫師再討論" in pg.text_content(".stem"),
          "麻醉：B10 卷 40 題；第 1 題原卷選項缺，改成翻面字卡")
    pg.click("#flipBtn")
    check("答案：A" in pg.text_content(".fc-back") and "Clopidogrel" in pg.text_content(".fc-back"), "麻醉：翻面看到答案與詳解")
    pg.click("#nextBtn")
    check("72-year-old" in pg.text_content(".stem") and pg.locator(".opt").count() == 5, "麻醉：缺題略過，接著是 B10 第 3 題（5 個選項）")
    pg.keyboard.press("3")
    check(pg.text_content(".verdict") == "答對" and "B10・單選第 3 題" in pg.text_content(".src"), "麻醉：B10 第 3 題答案 C，來源標出卷別題號")
    pg.click("#noLectures"); pg.click('#lectureChips .chip[title^="T03 "]'); pg.click("#startBtn")
    for _ in range(4):
        pg.keyboard.press("1"); pg.keyboard.press("Enter")
    pg.wait_for_function("document.querySelector('.qimg') && document.querySelector('.qimg').naturalWidth > 100", timeout=15000)
    check("airway" in pg.text_content(".stem") and "Mallampati" in pg.text_content(".opts"), "麻醉：老師舊題第 5 題的口腔附圖解密顯示")
    pg.keyboard.press("1")
    check(pg.text_content(".verdict") == "答對", "麻醉：Mallampati 附圖題答案 A（依詳解）")
    # 麻醉舊考古：只有 18 段各老師舊題，不含 B 屆考卷
    pg.click('#aneSeg button[data-v="舊考古"]')
    nT = pg.evaluate('QUESTIONS.filter(q=>q.subject==="麻醉"&&q.origin==="各老師舊題").length')
    titles = pg.eval_on_selector_all("#lectureChips .chip", "bs => bs.map(b => b.title)")
    check(len(titles) == 18 and all(t.startswith("T") for t in titles) and pg.locator(".chip-group").count() == 0
          and "各老師舊題" in pg.text_content("#chipLegend") and pg.locator("#subjActions button").count() == 0,
          "麻醉舊考古：18 段老師舊題，沒有 B 屆考卷")
    pg.click("#allLectures"); pg.click("#startBtn")
    check(f"/ {nT} " in pg.text_content("#progress") and "各老師舊題" in pg.text_content("#card .meta"), f"麻醉舊考古：全選 {nT} 題")
    pg.reload(); pg.wait_for_selector("body:not(.locked)", timeout=15000)
    check(pg.get_attribute('#aneSeg button[data-v="舊考古"]', "aria-checked") == "true", "麻醉：重新整理後記得「舊考古」")
    pg.click('#aneSeg button[data-v="考卷"]')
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
    pg.check('input[value="random"]')
    pg.click('#subjectSeg button[data-v="放射線學上"]')
    check(pg.is_visible("#bankSeg") and not pg.is_visible("#aneSeg"), "切回放射線學後題庫切換回來")
    # 放射考古：原卷截圖加密後在瀏覽器解密（RADK3-001 = B10 單選 5，兩張圖）
    pg.click('#bankSeg button[data-v="考古"]')
    pg.click("#noLectures"); pg.click('#lectureChips .chip[title^="RAD09 "]'); pg.check('input[value="order"]'); pg.click("#startBtn")
    pg.wait_for_function("[...document.querySelectorAll('.qimg')].length === 2 && [...document.querySelectorAll('.qimg')].every(i => i.naturalWidth > 100)", timeout=15000)
    check("progressive lower extremity" in pg.text_content(".stem") and "原題附圖" not in pg.text_content(".stem"),
          "放射：B10 單選 5 的兩張原卷截圖解密顯示，替代文字已拿掉")
    # 放射舊考古：14 段各老師舊題（題庫切換的第三個選項）
    pg.click('#bankSeg button[data-v="舊考古"]')
    nO = pg.evaluate('QUESTIONS.filter(q=>q.subject==="放射線學上"&&q.bank==="舊考古").length')
    titles = pg.eval_on_selector_all("#lectureChips .chip", "bs => bs.map(b => b.title)")
    check(nO == 108 and len(titles) == 14 and all(t.startswith("T") for t in titles) and "各老師舊題" in pg.text_content("#chipLegend"),
          f"放射舊考古：14 段共 {nO} 題")
    pg.click("#allLectures"); pg.click("#startBtn")
    check(f"/ {nO} " in pg.text_content("#progress") and "PA view" in pg.text_content(".stem"), "放射舊考古：依順序從張允中第 1 題開始")
    pg.keyboard.press("4")
    check(pg.text_content(".verdict") == "答對" and "張允中老師" in pg.text_content(".src"), "放射舊考古：第 1 題答案 D，來源標出老師")
    pg.click("#noLectures"); pg.click('#lectureChips .chip[title^="T11 "]'); pg.click("#startBtn")
    pg.keyboard.press("x")
    check("Subdural hematoma" in pg.text_content(".stem") and pg.text_content(".verdict") == "答對", "放射舊考古：是非題答 X 判對")
    pg.click("#allLectures")
    pg.click('#bankSeg button[data-v="考古"]')
    pg.click("#allLectures"); pg.check('input[value="random"]')
    # 找一個有題的題庫做作答流程
    pools = pg.evaluate('[...new Set(QUESTIONS.map(q=>q.subject+"|"+q.bank))]')
    subj, bank = pools[0].split("|")
    pg.click(f'#subjectSeg button[data-v="{subj}"]'); pg.click(f'#bankSeg button[data-v="{bank}"]')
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
    pg.check('input[value="order"]'); pg.click("#startBtn"); pg.click("#starBtn")
    check(pg.text_content("#starBtn") == "已標記", "標記按鈕")
    pg.check('input[value="star"]'); pg.click("#startBtn")
    check("第 1 / 1 題" in pg.text_content("#progress"), "標記模式只出 1 題")
    check(pg.query_selector("#hideBtn") is None and pg.query_selector('input[value="hidden"]') is None and "先隱藏" not in pg.text_content("body"),
          "「先隱藏」功能已移除")
    # 舊裝置記著已下架的科目 → 打開時改到麻醉
    old = new_ctx(b).new_page()
    old.add_init_script("localStorage.getItem('drill-v1') || localStorage.setItem('drill-v1', JSON.stringify({prefs: {subject: '生死學', bank: '考古'}}))")
    unlock(old)
    check(old.evaluate("document.body.dataset.subject") == "麻醉" and "/" in old.text_content("#progress"), "舊裝置記著生死學 → 自動改成麻醉考古")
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
        B.click(f'#subjectSeg button[data-v="{subj}"]'); B.click(f'#bankSeg button[data-v="{bank}"]')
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
    m = new_ctx(b, viewport={"width": 390, "height": 844}, is_mobile=True).new_page()
    unlock(m)
    m.click(f'#subjectSeg button[data-v="{subj}"]'); m.click(f'#bankSeg button[data-v="{bank}"]')
    m.click(".opt >> nth=0")
    if m.query_selector("#submitBtn"): m.click("#submitBtn")
    m.screenshot(path=str(out / "mobile.png"), full_page=True)
    check(m.evaluate("document.documentElement.scrollWidth <= 392"), "手機版沒有橫向捲動")
    check(not errs, f"沒有 JS 錯誤 {errs}")
    b.close()
print("全部通過" if not fails else f"{len(fails)} 項失敗")
sys.exit(1 if fails else 0)
