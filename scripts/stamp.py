"""在 index.html 的 css/js 網址後面加上內容雜湊（?v=xxxxxxxx），改了檔案瀏覽器就會抓新版，不會吃舊快取。
build.py 最後會自動跑；只改 app.js / style.css 時手動跑：python3 scripts/stamp.py
smoke_test.py 會檢查雜湊是不是最新的。"""
import hashlib, pathlib, re

ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ["style.css", "config.js", "merge.js", "data/questions.enc.js", "app.js", "gate.js"]


def stamped():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    for a in ASSETS:
        v = hashlib.sha256((ROOT / a).read_bytes()).hexdigest()[:8]
        html, n = re.subn(r'((?:src|href)=")' + re.escape(a) + r'(\?v=[0-9a-f]*)?"', rf'\g<1>{a}?v={v}"', html)
        assert n == 1, f"index.html 找不到 {a}"
    return html


def main():
    p = ROOT / "index.html"
    new = stamped()
    if new != p.read_text(encoding="utf-8"):
        p.write_text(new, encoding="utf-8")
        print("index.html 版本號已更新")


if __name__ == "__main__":
    main()
