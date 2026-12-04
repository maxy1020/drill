# 大五上刷題：生死學・放射線學（上）・Anki 三科字卡・眼科考古・內科考古

刷題網站，用 GitHub Pages 提供，題庫需要密碼才能解開。作答紀錄可以跨裝置同步。

## 運作方式
- **題庫加密**：`data/questions.enc.js` 是 AES-256-GCM 密文，金鑰由密碼經 PBKDF2-SHA256（310,000 次）推導。網頁輸入密碼後在瀏覽器解密，這台裝置會記住金鑰。repo 裡沒有題目明文。
- **跨裝置同步**：`sync-worker/` 是 Cloudflare Worker + D1。每台裝置輸入同一組同步碼，作答紀錄和標記就會合併。
  - 同一題取最新一次作答；「清除作答紀錄」會同步到所有裝置。
  - 伺服器只存同步碼的 SHA-256，合併規則在 `merge.js`，網頁和伺服器共用。
  - 伺服器網址寫在 `config.js`。
- 沒有網路或同步伺服器時，紀錄存在本機（localStorage），恢復連線後自動補上。

## 更新題目（需要本機的題庫原始檔與 `scripts/secrets.json`，兩者都不在 repo 裡）
- 內科考古讀 `../../內科/_export/`（Codex 前處理的 questions.jsonl + img/），由 `scripts/im.py` 修正已知問題後轉成題目。圖片在 build 時逐張加密成 `data/img/*.bin`，網頁打開題目時才用同一把金鑰解密。
- 眼科考古以 `../../門診急診/眼科/眼科考古題與詳解整理.md` 為準（`scripts/oph.py` 解析：第 1–20 題依「變體 [卷別]」展開成各卷版本，第 21–23 題問答做成翻面字卡）。改 MD 後重跑 build.py 即可。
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
