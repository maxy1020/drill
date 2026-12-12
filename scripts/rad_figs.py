#!/usr/bin/env python3
"""從放射原卷裁出題庫有收錄的附圖，輸出到 題庫/圖/RAD/。

座標是 PDF 頁面的 point；大型截圖的原始 bbox 常延伸到頁外，這裡依實際
渲染頁面量取可見影像（及圖上標籤、原卷圖說），避免把整頁文字一併裁入。
同題共用圖另存出處相符的檔名，以符合題庫建置檢查。
"""
from pathlib import Path
import os
import sys

try:
    import fitz
except ModuleNotFoundError:
    # Homebrew Python 3.14 on this machine lacks PyMuPDF; 3.12 has it.
    fallback = Path("/usr/local/bin/python3.12")
    if not fallback.is_file() or Path(sys.executable).resolve() == fallback.resolve():
        raise
    os.execv(str(fallback), [str(fallback), *sys.argv])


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
    (13, "B09 單選 1", "B09-單選-1.png", (105, 105, 308, 293)),
    (13, "B09 單選 5", "B09-單選-5.png", (103, 497, 336, 673)),
    (20, "B08 單選 1", "B08-單選-1.png", (104, 165, 507, 433)),
    (20, "B08 單選 2", "B08-單選-2.png", (105, 559, 254, 725)),
    (21, "B08 單選 3", "B08-單選-3.png", (291, 100, 520, 241)),
    (21, "B08 單選 4", "B08-單選-4.png", (105, 391, 332, 649)),
    (22, "B08 單選 5", "B08-單選-5-1.png", (97, 135, 483, 400)),
    (22, "B08 單選 5", "B08-單選-5-2.png", (95, 416, 453, 665)),
    (27, "B07 單選 4", "B07-單選-4.png", (270, 228, 535, 382)),
    (27, "B07 單選 5", "B07-單選-5.png", (328, 418, 539, 587)),
    (27, "B07 單選 6", "B07-單選-6.png", (303, 588, 531, 760)),
    (28, "B07 單選 7", "B07-單選-7.png", (279, 71, 512, 250)),
    (28, "B07 單選 8", "B07-單選-8.png", (284, 286, 540, 436)),
    (31, "B07 單選 22", "B07-單選-22.png", (307, 42, 540, 250)),
    (38, "B06 單選 5", "B06-單選-5.png", (313, 39, 539, 311)),
    (38, "B06 單選 6", "B06-單選-6.png", (313, 312, 539, 560)),
    (38, "B06 單選 7", "B06-單選-7.png", (313, 312, 539, 560)),
    (39, "B06 單選 8", "B06-單選-8.png", (311, 75, 532, 302)),
    (39, "B06 單選 9", "B06-單選-9.png", (311, 375, 531, 610)),
    (48, "B05 單選 1", "B05-單選-1.png", (325, 251, 531, 502)),
    (49, "B05 單選 3", "B05-單選-3.png", (104, 61, 539, 198)),
    (49, "B05 單選 4", "B05-單選-4.png", (354, 313, 529, 540)),
    (61, "B03 單選 1", "B03-單選-1.png", (385, 82, 534, 264)),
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
