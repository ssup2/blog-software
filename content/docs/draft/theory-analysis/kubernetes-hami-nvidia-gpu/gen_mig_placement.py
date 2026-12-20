#!/usr/bin/env python3
# [Figure 6], [Figure 7]의 MIG Instance 배치도 생성 Script.
# images/mig-a100-profile.png ([Figure 4])에서 추출한 팔레트로 같은 스타일을 유지한다.
#   python3 gen_mig_placement.py
from PIL import Image, ImageDraw, ImageFont

TITLE_BG = (232, 239, 219)  # header green
C_2G = (240, 215, 214)      # 2g pink
C_3G = (214, 235, 242)      # 3g light blue
C_1G = (226, 220, 232)      # 1g lavender
C_IDLE = (240, 240, 240)    # idle/N-A gray
BORDER = (0, 0, 0)
WHITE = (255, 255, 255)
GRAY_TEXT = (110, 110, 110)

FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
f_title = ImageFont.truetype(FONT, 22)
f_cell = ImageFont.truetype(FONT, 19)
f_idx = ImageFont.truetype(FONT, 16)

M = 6          # outer margin
H_TITLE = 34
H_IDX = 24
H_ROW = 58


def draw_cell(d, x0, y0, x1, y1, bg, lines, font, fg=(0, 0, 0)):
    d.rectangle([x0, y0, x1, y1], fill=bg, outline=BORDER, width=1)
    total = sum(font.getbbox(l)[3] - font.getbbox(l)[1] for l in lines) + 4 * (len(lines) - 1)
    y = (y0 + y1) / 2 - total / 2
    for l in lines:
        bb = font.getbbox(l)
        w, h = bb[2] - bb[0], bb[3] - bb[1]
        d.text(((x0 + x1) / 2 - w / 2, y - bb[1]), l, font=font, fill=fg)
        y += h + 4


def render(path, title, rows, label_w, col_w):
    width = M * 2 + label_w + col_w * 8
    height = M * 2 + H_TITLE + H_IDX + H_ROW * len(rows)
    im = Image.new("RGB", (width, height), WHITE)
    d = ImageDraw.Draw(im)
    x0, y = M, M
    draw_cell(d, x0, y, width - M, y + H_TITLE, TITLE_BG, [title], f_title)
    y += H_TITLE
    # slice index row
    if label_w:
        draw_cell(d, x0, y, x0 + label_w, y + H_IDX, WHITE, [""], f_idx)
    for i in range(8):
        cx = x0 + label_w + col_w * i
        draw_cell(d, cx, y, cx + col_w, y + H_IDX, WHITE, [str(i)], f_idx, GRAY_TEXT)
    y += H_IDX
    for label, cells in rows:
        if label_w:
            draw_cell(d, x0, y, x0 + label_w, y + H_ROW, WHITE, label, f_cell)
        for start, size, bg, lines in cells:
            cx = x0 + label_w + col_w * start
            draw_cell(d, cx, y, x0 + label_w + col_w * (start + size), y + H_ROW, bg, lines, f_cell)
        y += H_ROW
    im.save(path)
    print("saved", path, im.size)


P2GA = (0, 2, C_2G, ["2g.10gb", "mig-2g-a"])
P2GB = (2, 2, C_2G, ["2g.10gb", "mig-2g-b"])
P2GC = (0, 2, C_2G, ["2g.10gb", "mig-2g-c"])
P3G = (4, 4, C_3G, ["3g.20gb", "mig-3g"])
IDLE0 = (0, 2, C_IDLE, ["2g.10gb", "(Idle)"])
IDLE2 = (2, 2, C_IDLE, ["2g.10gb", "(Idle)"])
P1GA = (2, 1, C_1G, ["1g.5gb", "mig-1g-a"])
P1GB = (3, 1, C_1G, ["1g.5gb", "mig-1g-b"])

render("images/mig-config8-placement.png",
       "Config 8 (A100 40GB MIG)",
       [(None, [P2GA, P2GB, P3G])],
       label_w=0, col_w=140)

render("images/mig-realloc-placement.png",
       "Idle MIG Instance Reuse and Reclaim (A100 40GB MIG)",
       [
           (["Config 8"], [P2GA, P2GB, P3G]),
           (["Delete", "mig-2g-a, mig-2g-b"], [IDLE0, IDLE2, P3G]),
           (["Create", "mig-2g-c"], [(0, 2, C_2G, ["2g.10gb", "mig-2g-c (reused)"]), IDLE2, P3G]),
           (["Create", "mig-1g-a, mig-1g-b"], [P2GC, P1GA, P1GB, P3G]),
       ],
       label_w=230, col_w=110)
