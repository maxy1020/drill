#!/usr/bin/env python3
"""從放射原卷裁出題庫有收錄的附圖，輸出到 題庫/圖/RAD/。

座標是 PDF 頁面的 point；大型截圖的原始 bbox 常延伸到頁外，這裡依實際
渲染頁面量取可見影像（及圖上標籤、原卷圖說），避免把整頁文字一併裁入。
未收錄的有圖題只記在 _mapping.md，不產生未使用的 PNG。
"""
from pathlib import Path

import fitz


ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT.parent / "放射線學（上）" / "B11放射考古題目.pdf"
OUT = ROOT / "題庫" / "圖" / "RAD"
SCALE = 2.5  # 180 dpi，超過 2x

# (PDF 頁碼，出處，PNG 檔名，頁面可見區域 x0, y0, x1, y1)
# B10 / B08 的第 5 題各由該屆頁面裁出兩張，儘管原卷影像相同仍各自存檔。
FIGURES = (
    (4, "B10 單選 5", "B10-單選-5-1.png", (97, 135, 483, 400)),
    (4, "B10 單選 5", "B10-單選-5-2.png", (95, 416, 453, 665)),
    (8, "B10 單選 20", "B10-單選-20.png", (103, 59, 294, 217)),
    (10, "B10 單選 33", "B10-單選-33.png", (101, 366, 279, 555)),
    (22, "B08 單選 5", "B08-單選-5-1.png", (97, 135, 483, 400)),
    (22, "B08 單選 5", "B08-單選-5-2.png", (95, 416, 453, 665)),
    (28, "B07 單選 7", "B07-單選-7.png", (279, 71, 512, 250)),
    (49, "B05 單選 4", "B05-單選-4.png", (354, 313, 529, 540)),
)


def main():
    if not PDF.is_file():
        raise SystemExit(f"找不到原卷：{PDF}")
    OUT.mkdir(parents=True, exist_ok=True)
    with fitz.open(PDF) as doc:
        for page_no, origin, filename, coords in FIGURES:
            page = doc[page_no - 1]
            clip = fitz.Rect(coords) & page.rect
            if clip.is_empty:
                raise ValueError(f"裁切範圍在頁外：{filename}")
            pix = page.get_pixmap(matrix=fitz.Matrix(SCALE, SCALE),
                                  clip=clip, colorspace=fitz.csRGB, alpha=False)
            pix.save(OUT / filename)
            print(f"{filename} ← PDF p{page_no} {origin} ({pix.width}×{pix.height})")
    print(f"完成：{len(FIGURES)} 張 PNG → {OUT}")


if __name__ == "__main__":
    main()
