#!/usr/bin/env python3
"""用 headless Chromium 實際操作網站：密碼鎖、作答、解析、多選、是非、切換題庫、錯題／標記模式、跨裝置同步、手機版。
網站經 Playwright 攔截以 https://drill.test/ 提供（不需要開本機伺服器）。
用法：python3 scripts/smoke_test.py [截圖資料夾] [--sync http://localhost:8787]
  --sync：同時測兩台裝置同步（先在 sync-worker/ 跑 npx wrangler dev --local --port 8787）"""
import json, sys, time, pathlib, mimetypes
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
args = [a for a in sys.argv[1:]]
sync_url = args[args.index("--sync") + 1] if "--sync" in args else ""
if sync_url: del args[args.index("--sync"):args.index("--sync") + 2]
out = pathlib.Path(args[0] if args else "/tmp")
PW = json.loads((ROOT / "scripts" / "secrets.json").read_text())["password"]
url = "https://drill.test/index.html"
fails = []
def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: fails.append(msg)

def serve(route):
    path = ROOT / route.request.url.split("drill.test/", 1)[1].split("#")[0].split("?")[0]
    if path.is_file() and ROOT in path.resolve().parents:
        route.fulfill(body=path.read_bytes(), content_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream")
    else:
        route.fulfill(status=404, body="")

def new_ctx(b, **kw):
    ctx = b.new_context(**kw)
    ctx.route("https://drill.test/**", serve)
    if sync_url:   # 公開網頁不能直接連 localhost（Chrome Private Network Access），用 https://sync.test 轉送
        ctx.route("https://sync.test/**", lambda r: r.fulfill(response=r.fetch(url=r.request.url.replace("https://sync.test", sync_url))))
        ctx.add_init_script("window.DRILL_CONFIG={syncUrl:'https://sync.test'}")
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
    for subj in ["生死學", "放射線學上"]:
        for bank in ["考古", "共筆"]:
            pg.click(f'#subjectSeg button[data-v="{subj}"]'); pg.click(f'#bankSeg button[data-v="{bank}"]')
            n = pg.evaluate(f'QUESTIONS.filter(q=>q.subject==="{subj}"&&q.bank==="{bank}").length')
            prog = pg.text_content("#progress")
            if n: check(f"/ {n} 題" in prog, f"{subj}/{bank}：進度顯示 {n} 題（{prog}）")
            else: check("沒有題目" in pg.text_content("#card"), f"{subj}/{bank}：無題時顯示空狀態")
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
    # 重新整理後紀錄還在
    pg.reload()
    pg.wait_for_selector("body:not(.locked)")
    check(pg.evaluate("Object.keys(JSON.parse(localStorage.getItem('drill-v1')).rec).length") > 0, "重新整理後作答紀錄仍在")
    check(pg.evaluate("Object.values(JSON.parse(localStorage.getItem('drill-v1')).star).filter(s=>s.on).length") == 1, "標記存成新格式 {on,t}")
    pg.screenshot(path=str(out / "desktop.png"), full_page=True)
    if sync_url:
        A, B = pg, new_ctx(b, viewport={"width": 1024, "height": 1366}).new_page()   # B 當平板
        B.on("pageerror", lambda e: errs.append(str(e)))
        A.click("#syncBox summary"); A.click("#syncNew")
        A.wait_for_function("document.querySelector('#syncState').textContent.startsWith('已同步')", timeout=10000)
        code = A.text_content("#syncCode")
        check(len(code) == 19, f"產生同步碼 {code}")
        a_done = A.evaluate("Object.keys(JSON.parse(localStorage.getItem('drill-v1')).rec).length")
        unlock(B, url + "#sync=" + code)
        B.wait_for_function("document.querySelector('#syncState').textContent.startsWith('已同步')", timeout=10000)
        check("#sync" not in B.url, "同步連結開啟後網址列的同步碼被移除")
        B.click("#syncBox summary")
        b_done = B.evaluate("Object.keys(JSON.parse(localStorage.getItem('drill-v1')).rec).length")
        check(b_done == a_done and a_done > 0, f"平板用同步連結後拿到同樣的作答紀錄（A {a_done} 題、B {b_done} 題）")
        B.click(f'#subjectSeg button[data-v="{subj}"]'); B.click(f'#bankSeg button[data-v="{bank}"]')
        B.check('input[value="order"]'); B.click("#startBtn")
        B.click(".opt >> nth=0")
        if B.query_selector("#submitBtn"): B.click("#submitBtn")
        B.click("#nextBtn"); B.click("#starBtn")   # 第 2 題加標記
        B.wait_for_timeout(2500)
        B.wait_for_function("document.querySelector('#syncState').textContent.startsWith('已同步')", timeout=10000)
        A.click("#syncNow")
        A.wait_for_function("Object.values(JSON.parse(localStorage.getItem('drill-v1')).star).filter(s=>s.on).length === 2", timeout=10000)
        check(True, "平板新加的標記同步回電腦")
        A.click("#resetBtn"); A.click("#resetBtn")
        A.wait_for_timeout(500)
        A.wait_for_function("document.querySelector('#syncState').textContent.startsWith('已同步')", timeout=10000)
        B.click("#syncNow")
        B.wait_for_function("Object.keys(JSON.parse(localStorage.getItem('drill-v1')).rec).length === 0", timeout=10000)
        check(True, "電腦清除紀錄後，平板同步也清空")
        B.click("#syncOff")
        check(B.is_visible("#syncInput"), "停止同步後回到輸入同步碼畫面")
        bad = new_ctx(b).new_page()
        bad.route("https://sync.test/**", lambda r: r.abort())
        unlock(bad); bad.click("#syncBox summary"); bad.fill("#syncInput", "ABCD-EFGH"); bad.click("#syncJoin")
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
