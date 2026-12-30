"""사진끼리 합성(①) 데모: 누끼 → 배경 위에 배치 → 그림자/색감 보정.

usage: python composite_demo.py <product.jpg> <background.jpg> <out_dir>
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from rembg import new_session, remove

FONT = "C:/Windows/Fonts/malgunbd.ttf"


def cutout(product_path: Path) -> Image.Image:
    session = new_session("isnet-general-use")
    img = Image.open(product_path).convert("RGB")
    rgba = remove(img, session=session, post_process_mask=True)
    bbox = rgba.getchannel("A").point(lambda a: 255 if a > 10 else 0).getbbox()
    return rgba.crop(bbox)


def checker(size, s=24):
    w, h = size
    bg = Image.new("RGB", size, (235, 235, 235))
    d = ImageDraw.Draw(bg)
    for y in range(0, h, s):
        for x in range(0, w, s):
            if (x // s + y // s) % 2:
                d.rectangle([x, y, x + s - 1, y + s - 1], fill=(205, 205, 205))
    return bg


def multiply_shadow(base: Image.Image, mask: Image.Image, opacity: float, color=(40, 25, 10)):
    base_np = np.asarray(base).astype(np.float32)
    m = (np.asarray(mask).astype(np.float32) / 255.0 * opacity)[..., None]
    shade = np.array(color, np.float32)[None, None, :]
    out = base_np * (1 - m) + (base_np * shade / 255.0) * m
    return Image.fromarray(out.clip(0, 255).astype(np.uint8))


def make_shadows(alpha: Image.Image, canvas_size, pos):
    """접지 그림자(진하고 좁게) + 드롭 그림자(넓고 흐리게)."""
    w, h = alpha.size
    hard = alpha.point(lambda a: 255 if a > 128 else 0)
    # drop shadow: 아래로 납작하게 눌러서 오른쪽 아래로 밀기 (왼쪽 위 광원 가정)
    flat = hard.resize((w, int(h * 0.55)))
    drop = Image.new("L", canvas_size, 0)
    drop.paste(flat, (pos[0] + int(w * 0.09), pos[1] + h - flat.size[1] + int(h * 0.07)))
    drop = drop.filter(ImageFilter.GaussianBlur(max(6, w // 18)))
    # contact shadow: 물체 바로 밑, 살짝 아래로
    contact = Image.new("L", canvas_size, 0)
    contact.paste(hard, (pos[0], pos[1] + max(2, h // 120)))
    contact = contact.filter(ImageFilter.GaussianBlur(max(2, w // 120)))
    return drop, contact


def color_match(product: Image.Image, bg_region: Image.Image, strength=0.16):
    """배경 평균색을 제품에 살짝 반사시켜 '붕 뜬 느낌'을 줄임."""
    rgb = np.asarray(product.convert("RGB")).astype(np.float32)
    bg_mean = np.asarray(bg_region.convert("RGB")).reshape(-1, 3).mean(0)
    tint = bg_mean / max(bg_mean.mean(), 1) * rgb.mean()
    out = rgb * (1 - strength) + (rgb * tint / max(rgb.mean(), 1)) * strength
    out = out * (238 / 255)  # 순백 하이라이트를 살짝 눌러 '오려붙인' 느낌 제거
    res = Image.fromarray(out.clip(0, 255).astype(np.uint8)).convert("RGBA")
    res.putalpha(product.getchannel("A"))
    return res


def place(bg: Image.Image, prod: Image.Image, scale: float, anchor=(0.5, 0.62)):
    W, H = bg.size
    pw = int(W * scale)
    ph = int(prod.size[1] * pw / prod.size[0])
    p = prod.resize((pw, ph), Image.LANCZOS)
    x = int(W * anchor[0] - pw / 2)
    y = int(H * anchor[1] - ph / 2)
    return p, (x, y)


def depth_blur(bg: Image.Image, max_radius=7):
    """위쪽(먼 곳)일수록 흐리게 → 실제 카메라 심도 흉내."""
    blurred = bg.filter(ImageFilter.GaussianBlur(max_radius))
    w, h = bg.size
    grad = np.clip(1 - np.linspace(0, 1, h) / 0.7, 0, 1) ** 1.5
    mask = Image.fromarray((np.repeat(grad[:, None], w, 1) * 255).astype(np.uint8))
    return Image.composite(blurred, bg, mask)


def compose(bg: Image.Image, prod: Image.Image, scale: float, good: bool, anchor=(0.5, 0.62)):
    bg = bg.convert("RGB").copy()
    if good and bg.getextrema()[0][0] < 250:
        bg = depth_blur(bg)
    p, pos = place(bg, prod, scale, anchor)
    if good:
        drop, contact = make_shadows(p.getchannel("A"), bg.size, pos)
        bg = multiply_shadow(bg, drop, 0.80)
        bg = multiply_shadow(bg, contact, 0.60)
        region = bg.crop((max(pos[0] - 50, 0), max(pos[1] - 50, 0),
                          min(pos[0] + p.size[0] + 50, bg.size[0]), min(pos[1] + p.size[1] + 50, bg.size[1])))
        p = color_match(p, region)
    bg.paste(p, pos, p)
    return bg


def vignette(img: Image.Image, amount=0.25):
    w, h = img.size
    y, x = np.ogrid[:h, :w]
    d = np.sqrt(((x - w / 2) / (w / 2)) ** 2 + ((y - h / 2) / (h / 2)) ** 2)
    m = 1 - amount * np.clip(d - 0.4, 0, 1)
    out = np.asarray(img).astype(np.float32) * m[..., None]
    return Image.fromarray(out.clip(0, 255).astype(np.uint8))


def fit(img: Image.Image, size):
    canvas = checker(size)
    im = img.copy()
    im.thumbnail((size[0] - 40, size[1] - 40))
    canvas.paste(im, ((size[0] - im.size[0]) // 2, (size[1] - im.size[1]) // 2))
    return canvas


def label(img: Image.Image, text: str, sub: str = ""):
    w, h = img.size
    bar = 110 if sub else 70
    out = Image.new("RGB", (w, h + bar), (255, 255, 255))
    out.paste(img, (0, bar))
    d = ImageDraw.Draw(out)
    d.text((20, 14), text, fill=(20, 20, 20), font=ImageFont.truetype(FONT, 34))
    if sub:
        d.text((20, 62), sub, fill=(110, 110, 110), font=ImageFont.truetype(FONT.replace("bd", ""), 24))
    return out


def main():
    product_path, bg_path, out_dir = map(Path, sys.argv[1:4])
    out_dir.mkdir(parents=True, exist_ok=True)

    cut = cutout(product_path)
    cut.save(out_dir / "1_cutout.png")
    ck = checker(cut.size)
    ck.paste(cut, (0, 0), cut)

    wood = Image.open(bg_path).convert("RGB").resize((1200, 800), Image.LANCZOS)
    naive = compose(wood, cut, 0.55, good=False)
    good = vignette(compose(wood, cut, 0.55, good=True))

    white = Image.new("RGB", (1000, 1000), (255, 255, 255))
    thumb = compose(white, cut, 0.78, good=True, anchor=(0.5, 0.52))

    ck.save(out_dir / "1_cutout_preview.jpg", quality=92)
    naive.save(out_dir / "2_naive.jpg", quality=92)
    good.save(out_dir / "3_good.jpg", quality=92)
    thumb.save(out_dir / "4_white_thumbnail.jpg", quality=92)

    # 비교 한 장
    tiles = [
        label(Image.open(product_path).convert("RGB").resize((600, 400)), "0. 원본", "흰 배경에서 찍은 상품 사진"),
        label(fit(ck, (600, 400)), "1. 누끼", "무료 오픈소스(rembg)로 자동 추출"),
        label(naive.resize((600, 400)), "2. 그냥 붙이기", "그림자 X · 색감 X → 붕 떠 보임"),
        label(good.resize((600, 400)), "3. 제대로 합성", "접지·드롭 그림자 + 색감 맞춤"),
    ]
    tw, th = tiles[0].size
    grid = Image.new("RGB", (tw * 2 + 30, th * 2 + 30), (255, 255, 255))
    for i, t in enumerate(tiles):
        t = t.resize((tw, th))
        grid.paste(t, ((i % 2) * (tw + 30), (i // 2) * (th + 30)))
    grid.save(out_dir / "0_compare.jpg", quality=92)
    print("saved to", out_dir)


if __name__ == "__main__":
    main()
