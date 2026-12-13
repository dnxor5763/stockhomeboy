"""카드뉴스 이미지 렌더링 (Pillow). 같은 함수로 릴스용 세로(9:16) 프레임도 만든다."""
from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT_BODY = ROOT / "assets/fonts/NotoSansKR.ttf"
FONT_HEAD = ROOT / "assets/fonts/BlackHanSans.ttf"


def _hex(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _font(path: Path, size: int, weight: str | None = None) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(path), size)
    if weight:
        try:
            f.set_variation_by_name(weight)
        except Exception:  # noqa: BLE001
            pass
    return f


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            cand = (cur + " " + word).strip()
            if draw.textlength(cand, font=font) <= max_w:
                cur = cand
                continue
            if cur:
                lines.append(cur)
            cur = ""
            for ch in word:  # 단어가 너무 길면 글자 단위
                if draw.textlength(cur + ch, font=font) > max_w and cur:
                    lines.append(cur)
                    cur = ch
                else:
                    cur += ch
        lines.append(cur)
    return lines


def _fit(draw, text, path, size, max_w, max_lines, weight=None, min_size=30):
    while size > min_size:
        f = _font(path, size, weight)
        lines = _wrap(draw, text, f, max_w)
        if len(lines) <= max_lines:
            return f, lines
        size -= 4
    f = _font(path, min_size, weight)
    return f, _wrap(draw, text, f, max_w)

SYMBOLS = set("▲▼△▽→←↑↓↗↘①②③④⑤⑥⑦⑧⑨·•※✓✔★☆♡%")


def _segments(text: str, head_font):
    """헤드라인 폰트에 없는 기호는 Noto Sans Black으로 대체."""
    alt = _font(FONT_BODY, head_font.size, "Black")
    segs, cur, cur_f = [], "", None
    for ch in text:
        f = alt if ch in SYMBOLS - {"%"} else head_font
        if f is not cur_f and cur:
            segs.append((cur, cur_f))
            cur = ""
        cur_f = f
        cur += ch
    if cur:
        segs.append((cur, cur_f))
    return segs


def _htext(d, xy, text, font, fill, anchor="la"):
    """헤드라인 텍스트 그리기 (anchor: la | ma | ra)."""
    if getattr(font, "path", "").endswith("NotoSansKR.ttf"):
        d.text(xy, text, font=font, fill=fill, anchor=anchor)
        return
    segs = _segments(text, font)
    total = sum(d.textlength(t, font=f) for t, f in segs)
    x = xy[0] - (total / 2 if anchor[0] == "m" else total if anchor[0] == "r" else 0)
    for t, f in segs:
        d.text((x, xy[1]), t, font=f, fill=fill, anchor="la")
        x += d.textlength(t, font=f)


class Painter:
    def __init__(self, cfg: dict, size: tuple[int, int], mood: str, seed: int):
        self.cfg, self.W, self.H = cfg, size[0], size[1]
        self.col = cfg["colors"]
        self.accent = _hex(self.col.get(mood, self.col["neutral"]))
        self.rng = random.Random(seed)
        self.vertical = self.H / self.W > 1.6
        # 릴스는 상단/하단 UI에 가리는 영역을 비워둔다
        self.top = int(self.H * (0.13 if self.vertical else 0.07))
        self.bottom = int(self.H * (0.80 if self.vertical else 0.90))
        self.margin = int(self.W * 0.085)
        self._bg = self._background()

    def _background(self) -> Image.Image:
        W, H = self.W, self.H
        top, bot = _hex(self.col["bg_top"]), _hex(self.col["bg_bottom"])
        grad = Image.new("RGB", (1, H))
        for y in range(H):
            t = y / H
            grad.putpixel((0, y), tuple(int(top[i] * (1 - t) + bot[i] * t) for i in range(3)))
        img = grad.resize((W, H))

        glow = Image.new("RGB", (W, H), (0, 0, 0))
        g = ImageDraw.Draw(glow)
        cx, cy, r = int(W * 0.85), int(H * 0.12), int(W * 0.55)
        g.ellipse([cx - r, cy - r, cx + r, cy + r], fill=tuple(int(c * 0.35) for c in self.accent))
        glow = glow.filter(ImageFilter.GaussianBlur(W // 5))
        img = ImageChops.add(img, glow)

        d = ImageDraw.Draw(img, "RGBA")
        step = W // 9
        for x in range(0, W, step):
            d.line([(x, 0), (x, H)], fill=(255, 255, 255, 8))
        for y in range(0, H, step):
            d.line([(0, y), (W, y)], fill=(255, 255, 255, 8))
        # 은은한 차트 라인
        pts, y = [], H * 0.72
        for i in range(13):
            y += self.rng.uniform(-1, 1) * H * 0.035
            pts.append((i * W / 12, y))
        d.line(pts, fill=self.accent + (40,), width=max(3, W // 300), joint="curve")
        return img

    def canvas(self):
        img = self._bg.copy()
        return img, ImageDraw.Draw(img, "RGBA")

    def header(self, d, page: str = ""):
        f = _font(FONT_BODY, int(self.W * 0.03), "Bold")
        y = self.top - int(self.W * 0.07)
        d.rounded_rectangle([self.margin, y, self.margin + int(self.W * 0.012), y + int(self.W * 0.036)],
                            radius=4, fill=self.accent)
        d.text((self.margin + int(self.W * 0.028), y - 4), self.cfg["brand"]["name"], font=f,
               fill=_hex(self.col["sub"]))
        if page:
            d.text((self.W - self.margin, y - 4), page, font=f, fill=_hex(self.col["sub"]), anchor="ra")

    def footer(self, d):
        f = _font(FONT_BODY, int(self.W * 0.027), "Medium")
        d.text((self.W // 2, self.bottom + int(self.W * 0.03)), self.cfg["brand"]["handle"], font=f,
               fill=_hex(self.col["sub"]) + (200,), anchor="ma")

    # ── 슬라이드 종류별 ─────────────────────────────────────────
    def cover(self, s: dict, tag: str) -> Image.Image:
        img, d = self.canvas()
        self.header(d)
        W, m = self.W, self.margin
        ft = _font(FONT_BODY, int(W * 0.032), "Bold")
        tw = d.textlength(tag, font=ft)
        y = int(self.H * (0.30 if self.vertical else 0.24))
        pad = int(W * 0.02)
        d.rounded_rectangle([m, y, m + tw + pad * 2, y + int(W * 0.062)], radius=40, fill=self.accent)
        d.text((m + pad, y + int(W * 0.008)), tag, font=ft, fill=(255, 255, 255))
        y += int(W * 0.11)

        fh, lines = _fit(d, s["hook"], FONT_HEAD, int(W * 0.125), W - 2 * m, 3)
        lh = int(fh.size * 1.22)
        for i, ln in enumerate(lines):
            color = self.accent if i == len(lines) - 1 and len(lines) > 1 else _hex(self.col["text"])
            _htext(d, (m, y), ln, fh, color)
            y += lh
        if s.get("hook_sub"):
            y += int(W * 0.03)
            d.line([(m, y), (m + int(W * 0.12), y)], fill=_hex(self.col["text"]) + (120,), width=4)
            y += int(W * 0.04)
            fs, sl = _fit(d, s["hook_sub"], FONT_BODY, int(W * 0.046), W - 2 * m, 2, "Medium")
            for ln in sl:
                d.text((m, y), ln, font=fs, fill=_hex(self.col["sub"]))
                y += int(fs.size * 1.45)
        swipe = "▶ 넘겨서 확인" if not self.vertical else ""
        if swipe:
            fsw = _font(FONT_BODY, int(W * 0.03), "Bold")
            d.text((W - m, self.bottom - int(W * 0.02)), swipe, font=fsw, fill=self.accent, anchor="rb")
        self.footer(d)
        return img

    def content(self, s: dict, idx: int, total: int) -> Image.Image:
        img, d = self.canvas()
        self.header(d, f"{idx}/{total}")
        W, m = self.W, self.margin
        has_stat = bool(s.get("stat"))
        y = int(self.H * (0.25 if self.vertical else 0.17))

        r = int(W * 0.045)
        d.ellipse([m, y, m + 2 * r, y + 2 * r], fill=self.accent)
        d.text((m + r, y + r), str(idx), font=_font(FONT_HEAD, int(r * 1.1)), fill=(255, 255, 255), anchor="mm")
        y += 2 * r + int(W * 0.045)

        fh, tl = _fit(d, s["title"], FONT_HEAD, int(W * 0.085), W - 2 * m, 2)
        for ln in tl:
            _htext(d, (m, y), ln, fh, _hex(self.col["text"]))
            y += int(fh.size * 1.25)
        y += int(W * 0.03)

        if has_stat:
            stat = s["stat"]
            c = (_hex(self.col["up"]) if "▲" in stat or stat.strip().startswith("+")
                 else _hex(self.col["down"]) if "▼" in stat or stat.strip().startswith("-")
                 else self.accent)
            fs, _ = _fit(d, stat, FONT_HEAD, int(W * 0.15), W - 2 * m, 1)
            _htext(d, (m, y), stat, fs, c)
            y += int(fs.size * 1.3)

        box_top = y
        fb, bl = _fit(d, s["body"], FONT_BODY, int(W * 0.05), W - 2 * m - int(W * 0.06), 6, "Medium")
        lh = int(fb.size * 1.55)
        box_h = lh * len(bl) + int(W * 0.07)
        d.rounded_rectangle([m, box_top, W - m, box_top + box_h], radius=int(W * 0.03),
                            fill=(255, 255, 255, 14), outline=(255, 255, 255, 30), width=2)
        ty = box_top + int(W * 0.035)
        for ln in bl:
            d.text((m + int(W * 0.03), ty), ln, font=fb, fill=_hex(self.col["text"]))
            ty += lh
        self.footer(d)
        return img

    def outro(self, s: dict) -> Image.Image:
        img, d = self.canvas()
        self.header(d)
        W, m = self.W, self.margin
        y = int(self.H * (0.32 if self.vertical else 0.25))
        fh, lines = _fit(d, self.cfg["brand"]["cta"], FONT_HEAD, int(W * 0.085), W - 2 * m, 3)
        for ln in lines:
            _htext(d, (W // 2, y), ln, fh, _hex(self.col["text"]), "ma")
            y += int(fh.size * 1.3)
        y += int(W * 0.05)
        fb = _font(FONT_BODY, int(W * 0.055), "Bold")
        hw = d.textlength(self.cfg["brand"]["handle"], font=fb)
        pad = int(W * 0.04)
        d.rounded_rectangle([W // 2 - hw / 2 - pad, y, W // 2 + hw / 2 + pad, y + int(W * 0.11)],
                            radius=60, fill=self.accent)
        d.text((W // 2, y + int(W * 0.055)), self.cfg["brand"]["handle"], font=fb, fill=(255, 255, 255), anchor="mm")
        y += int(W * 0.2)
        icons = "♡ 좋아요   💬 댓글   ↗ 저장"
        fi = _font(FONT_BODY, int(W * 0.036), "Medium")
        d.text((W // 2, y), icons.replace("💬", "□"), font=fi, fill=_hex(self.col["sub"]), anchor="ma")

        fd, dl = _fit(d, self.cfg["brand"]["disclaimer"], FONT_BODY, int(W * 0.026), W - 2 * m, 3, "Regular")
        dy = self.bottom - int(fd.size * 1.5) * len(dl)
        for ln in dl:
            d.text((W // 2, dy), ln, font=fd, fill=_hex(self.col["sub"]) + (170,), anchor="ma")
            dy += int(fd.size * 1.5)
        return img


def render_slides(script: dict, cfg: dict, size: tuple[int, int], out_dir: Path,
                  category: str, seed: int = 0) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    p = Painter(cfg, size, script.get("mood", "neutral"), seed)
    tag = "오늘의 시황" if category == "market" else "절세·저축 꿀팁"
    slides = script["slides"]
    imgs = [p.cover(script, tag)]
    imgs += [p.content(s, i + 1, len(slides)) for i, s in enumerate(slides)]
    imgs.append(p.outro(script))
    paths = []
    for i, im in enumerate(imgs):
        path = out_dir / f"slide_{i:02d}.jpg"
        im.convert("RGB").save(path, quality=93)
        paths.append(path)
    return paths
