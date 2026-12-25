"""Compose a labelled comparison sheet (PNG) from rendered images.

  python3 sheet.py spec.json out.png

spec.json:
{
  "title":    "one line headline",
  "subtitle": ["line under the title", "second line"],
  "cols":     ["正面（+X 看）", "俯视（画面右 = 前方）"],
  "cell":     [620, 349],            // optional, per-image box in px
  "rows": [
    {"label":  "A. Ready [Isaac v4.0]", "color": [20, 90, 160],
     "lines":  ["左臂 J1..J7 = ...", "右臂 J1..J7 = ...", "结论：成立 — 双臂对称"],
     "imgs":   ["/abs/a_front.png", "/abs/a_top.png"]}
  ]
}

Missing images are drawn as an empty placeholder so half-finished sheets still
render. Dynamically sizes row headers for 1..N lines and expands canvas width
if title/subtitle/lines exceed the image grid width.
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
    '/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc',
    '/usr/share/fonts/truetype/arphic/uming.ttc',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
]


def font(size):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def fit(img, w, h, bg=(238, 238, 242)):
    r = min(w / img.width, h / img.height)
    im = img.resize((max(1, int(img.width * r)), max(1, int(img.height * r))), Image.LANCZOS)
    canvas = Image.new('RGB', (w, h), bg)
    canvas.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    return canvas


def row_header_height(row):
    n_lines = len(row.get('lines', []))
    return max(44, 40 + 24 * n_lines)


def main():
    if len(sys.argv) != 3:
        sys.exit('usage: sheet.py spec.json out.png')
    with open(sys.argv[1], encoding='utf-8') as f:
        spec = json.load(f)
    out = sys.argv[2]

    cell = tuple(spec.get('cell', [620, 349]))
    rows = spec.get('rows', [])
    if not rows:
        sys.exit('ERROR: spec.json has no rows')
    max_imgs = max((len(r.get('imgs', [])) for r in rows), default=1) or 1
    cols = list(spec.get('cols') or [])
    cols.extend([''] * max(0, max_imgs - len(cols)))
    pad = int(spec.get('pad', 16))
    subtle = spec.get('subtitle', [])
    title_str = spec.get('title', '')
    header = 68 + 26 * len(subtle)

    f_title = font(30)
    f_sub = font(19)
    f_label = font(24)
    f_line = font(18)
    f_placeholder = font(20)

    # Measure text widths so long lines are never clipped by narrow column grids
    dummy = ImageDraw.Draw(Image.new('RGB', (8, 8)))
    max_text_w = int(dummy.textlength(title_str, font=f_title)) + 2 * pad + 16
    for s in subtle:
        max_text_w = max(max_text_w, int(dummy.textlength(s, font=f_sub)) + 2 * pad + 16)
    for r in rows:
        max_text_w = max(max_text_w, int(dummy.textlength(r.get('label', ''), font=f_label)) + 2 * pad + 16)
        for ln in r.get('lines', []):
            max_text_w = max(max_text_w, int(dummy.textlength(ln, font=f_line)) + 2 * pad + 40)

    grid_W = pad + len(cols) * cell[0] + max(0, len(cols) - 1) * pad + pad
    W = max(grid_W, max_text_w)
    H = header + sum(row_header_height(r) + cell[1] + pad for r in rows) + pad

    img = Image.new('RGB', (W, H), (250, 250, 252))
    d = ImageDraw.Draw(img)
    d.text((pad + 6, 14), title_str, font=f_title, fill=(20, 24, 32))
    for i, line in enumerate(subtle):
        d.text((pad + 6, 56 + 26 * i), line, font=f_sub, fill=(70, 76, 90))

    y = header
    for row in rows:
        rh = row_header_height(row)
        d.text((pad + 6, y), row.get('label', ''), font=f_label, fill=(20, 24, 32))
        color = tuple(row.get('color', (60, 60, 70)))
        for i, line in enumerate(row.get('lines', [])):
            d.text((pad + 30, y + 34 + 24 * i), line, font=f_line,
                   fill=color if i < 2 else (90, 96, 110))
        yy = y + rh
        for i, name in enumerate(row.get('imgs', [])):
            x = pad + i * (cell[0] + pad)
            if name and os.path.exists(name):
                with Image.open(name) as src_im:
                    img.paste(fit(src_im.convert('RGB'), *cell), (x, yy))
            else:
                d.rectangle([x, yy, x + cell[0] - 1, yy + cell[1] - 1], fill=(238, 238, 242))
                d.text((x + cell[0] // 2 - 40, yy + cell[1] // 2 - 10),
                       '（未渲染）', font=f_placeholder, fill=(150, 150, 160))
            d.rectangle([x, yy, x + cell[0] - 1, yy + cell[1] - 1], outline=(210, 214, 222), width=2)
            head = cols[i] if i < len(cols) else ''
            if head:
                tw = d.textlength(head, font=f_line)
                d.rectangle([x + 6, yy + 6, x + 6 + tw + 12, yy + 30], fill=(255, 255, 255))
                d.text((x + 12, yy + 8), head, font=f_line, fill=(90, 96, 110))
        y += rh + cell[1] + pad

    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    img.save(out)
    print('SAVED', out, img.size)


if __name__ == '__main__':
    main()
