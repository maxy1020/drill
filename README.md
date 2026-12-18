# 大五上刷題：急診考古・內科考古

刷題網站，用 GitHub Pages 提供，題庫需要密碼才能解開。作答紀錄可以跨裝置同步。

## 運作方式
- **題庫加密**：`data/questions.enc.js` 是 AES-256-GCM 密文，金鑰由密碼經 PBKDF2-SHA256（310,000 次）推導。網頁輸入密碼後在瀏覽器解密，這台裝置會記住金鑰。repo 裡沒有題目明文。
- **跨裝置同步**：`sync-worker/` 是 Cloudflare Worker + D1。每台裝置輸入同一組同步碼，作答紀錄和標記就會合併。
  - 同一題取最新一次作答；「清除作答紀錄」會同步到所有裝置。
  - 伺服器只存同步碼的 SHA-256，合併規則在 `merge.js`，網頁和伺服器共用。
  - 伺服器網址寫在 `config.js`。
- 沒有網路或同步伺服器時，紀錄存在本機（localStorage），恢復連線後自動補上。

## 更新題目（需要本機的題庫原始檔與 `scripts/secrets.json`，兩者都不在 repo 裡）
- 急診考古讀 `../../門診急診/急診/題目/急診考古彙整.md`（`scripts/er.py` 解析，格式寫在該檔開頭的 docstring）。同一題在好幾屆考過只收一次，「出處」列出每一屆題號；網頁選任何一屆都會出，全選不重複。答案以原卷為準，爭議寫在答案後的括號，網站顯示在詳解第一行。詳解附圖放在同資料夾的 `急診考古圖/`，檔名限英數與 `-`。改 MD 後重跑 build.py 即可。
- 內科考古讀 `../../內科/_export/`（Codex 前處理的 questions.jsonl + img/），由 `scripts/im.py` 修正已知問題後轉成題目。圖片在 build 時逐張加密成 `data/img/*.bin`，網頁打開題目時才用同一把金鑰解密。
- （已下架）麻醉考古直接讀 `../麻醉學/B11麻醉考古題目.pdf` 與 `B11麻醉考古詳解.pdf`（`scripts/ane.py`）。題號與選項字母在 PDF 裡是小圖片，依版面位置切題；答案取詳解表，並和每段的簡答表交叉比對，不一致會在 build 時報 WARN。原卷缺選項或沒有標準答案的題、問答題做成翻面字卡；題目與詳解的附圖裁成 PNG 後加密。
- （已下架）放射考古附圖：`python3 scripts/rad_figs.py` 從 `../放射線學（上）/B11放射考古題目.pdf` 裁出原卷影像到 `題庫/圖/RAD/`（檔名＝出處，如 `B10-單選-5-1.png`），題目用 `附圖：` 欄位引用，build 時加密成 `data/img/rad-*.bin`。對應表在 `題庫/圖/RAD/_mapping.md`。
- （已下架）舊考古（各老師舊題，不含 B10–B03 考卷）：麻醉在「依堂次／依考卷／舊考古」第三個按鈕，只出 18 段老師舊題；放射在題庫切換「考古精選／共筆重點／舊考古」，是 `scripts/ane.py` 用 `cfg=RAD` 從 `../放射線學（上）/B11放射考古題目.pdf`＋`詳解.pdf` 解析的 14 段老師舊題（108 題，題號 RADO-T01-S01…，詳解附圖 `data/img/rado-*.bin`）。放射的 B 卷題仍是 `題庫/考古/` 的手工版，舊考古不會混進「考古精選」。
- （已下架）麻醉考古有兩種分法（網頁上「依堂次／依考卷」切換，作答紀錄共用）。每題屬於哪一堂寫在 `題庫/麻醉堂次.tsv`（題號、堂次代碼 L01–L15，L99＝15 堂都沒教）；要改就改第二欄再跑 build.py，漏題或代碼錯會報 ERROR。
- 已下架：生死學、眼科（2026-12-10），麻醉、放射線學上（2026-12-18）。原始檔都還在；在 `scripts/build.py` 的 `RETIRED` 拿掉科目名稱（麻醉要連「麻醉學」一起拿掉，那是 Anki 牌組名稱）、`index.html` 加回科目按鈕就會恢復。Anki 字卡依牌組科目一起拿掉，三個牌組科目（生死學、麻醉、放射）都已下架，所以沒有 Anki 按鈕。
- （已下架）眼科考古以 `../../門診急診/眼科/眼科考古題與詳解整理.md` 為準（`scripts/oph.py` 解析：第 1–20 題依「變體 [卷別]」展開成各卷版本，第 21–23 題問答做成翻面字卡）。改 MD 後重跑 build.py 即可。
```bash
python3 scripts/build.py          # 檢查題庫格式 → 重新加密輸出 data/questions.enc.js
python3 scripts/stamp.py          # 只改 app.js / style.css 時跑：更新 index.html 的 ?v= 版本號，瀏覽器才會抓新版（build.py 會自動跑）
python3 scripts/smoke_test.py /tmp --sync http://localhost:8787   # 選用：先在 sync-worker/ 跑 npx wrangler dev --local --port 8787
git add -A && git commit -m "更新題庫" && git push
```
換密碼：改 `scripts/secrets.json` 的 `password`，然後跑 `build.py`、push。各裝置下次打開時會要求輸入新密碼，同步紀錄不受影響。

## 同步伺服器部署（Cloudflare）
```bash
cd sync-worker
npx wrangler d1 create drill-sync                 # 把印出的 database_id 填進 wrangler.toml
npx wrangler d1 execute drill-sync --remote --file schema.sql
python3 -c "import json;print(json.load(open('../scripts/secrets.json'))['syncToken'])" | npx wrangler secret put SYNC_TOKEN
npx wrangler deploy                               # 把印出的 workers.dev 網址填進 ../config.js
```
