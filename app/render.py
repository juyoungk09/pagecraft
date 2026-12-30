"""상세페이지 HTML 렌더링 + 860px 이미지/썸네일 내보내기."""
import mimetypes
import threading
import zipfile
from urllib.parse import unquote, urlparse

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape
from PIL import Image

from . import config, storage

TYPE_LABELS = {
    "hero": "첫 화면", "problem": "고객 불편", "benefits": "장점", "scene": "연출 컷",
    "how_it_works": "작동 원리", "install_steps": "설치·사용 방법", "specs": "제품 정보",
    "sizes": "사이즈", "reviews": "후기", "faq": "자주 묻는 질문", "notice": "주의사항",
}
# 상세페이지를 나누는 기준 높이(px). 섹션 중간은 자르지 않는다. 1이면 섹션마다, None이면 나누지 않는다
SPLITS = {"1200": 1200, "2400": 2400, "4000": 4000, "section": 1, "none": None}

_env = Environment(loader=FileSystemLoader(config.TEMPLATE_DIR), autoescape=select_autoescape(["html", "j2"]))
_env.filters["nl2br"] = lambda s: Markup("<br>".join(str(escape(x)) for x in (s or "").split("\n")))


def asset(pid: str, rel: str) -> str:
    return f"/files/products/{pid}/{rel}"


def page_html(product: dict, export: bool = False) -> str:
    pid = product["id"]
    card = product.get("card") or {}
    page = product.get("page") or {"sections": []}
    sections = []
    for s in page["sections"]:
        s = dict(s)
        sel = (s.get("image") or {}).get("selected")
        s["image_url"] = asset(pid, sel) if sel else None
        sections.append(s)
    products = storage.files_of(product, "product")
    return _env.get_template("page.html.j2").render(
        product=product,
        card=card,
        sections=sections,
        type_labels=TYPE_LABELS,
        step_photos=[asset(pid, f["path"]) for f in storage.files_of(product, "step")],
        review_photos=[asset(pid, f["path"]) for f in storage.files_of(product, "review") if f.get("consent")],
        hero_fallback=asset(pid, products[0]["path"]) if products else None,
        export=export,
    )


def thumb_html(product: dict, mode: str) -> str:
    pid = product["id"]
    page = product.get("page") or {}
    badges = page.get("thumbnail_badges", [])[:3]
    src, fit = None, "contain"
    if mode == "scene":
        for s in page.get("sections", []):
            sel = (s.get("image") or {}).get("selected")
            if sel and sel.startswith("images/"):
                src, fit = asset(pid, sel), "cover"
                break
    if not src:
        products = storage.files_of(product, "product")
        if products:
            src, fit = asset(pid, products[0]["path"]), "contain"
    return _env.get_template("thumb.html.j2").render(src=src, fit=fit, badges=badges)


def _launch(p):
    # 설치된 Edge/Chrome을 먼저 사용 → 별도 브라우저 다운로드 불필요
    for channel in ("msedge", "chrome", None):
        try:
            return p.chromium.launch(channel=channel) if channel else p.chromium.launch()
        except Exception:
            continue
    raise RuntimeError("이미지 저장에 필요한 브라우저(Edge/Chrome)를 찾지 못했습니다.")


def _split_points(bounds: list[list[float]], total_h: int, max_h: int) -> list[int]:
    """섹션 경계에서만 자르되, 한 조각이 max_h를 넘지 않게(한 섹션이 더 길면 그대로 둔다)."""
    cuts, start = [0], 0
    ends = [int(b[1]) for b in bounds]
    for i, end in enumerate(ends):
        nxt = ends[i + 1] if i + 1 < len(ends) else None
        if nxt is not None and nxt - start > max_h and end > start:
            cuts.append(end)
            start = end
    cuts.append(total_h)
    return sorted(set(cuts))


_export_slots = threading.Semaphore(2)  # 브라우저를 한꺼번에 너무 많이 띄우지 않게
_HOST = "http://pagecraft.local"


def _serve(pid: str, product: dict):
    """저장용 브라우저의 모든 요청을 여기서 처리한다. 이 상품의 파일과 글꼴만 내준다."""
    prefix = f"/files/products/{pid}/"

    def handle(route):
        url = urlparse(route.request.url)
        if url.netloc == "cdn.jsdelivr.net":
            return route.continue_()
        if url.netloc != "pagecraft.local":
            return route.abort()
        path = unquote(url.path)
        if path == "/page":
            return route.fulfill(body=page_html(product, export=True), content_type="text/html; charset=utf-8")
        if path in ("/scene", "/white"):
            return route.fulfill(body=thumb_html(product, path[1:]), content_type="text/html; charset=utf-8")
        f = storage.public_file(pid, path[len(prefix):]) if path.startswith(prefix) else None
        if not f:
            return route.fulfill(status=404, body="")
        route.fulfill(body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0] or "application/octet-stream")

    return handle


def export(pid: str) -> list[str]:
    with _export_slots:
        return _export(pid)


def _export(pid: str) -> list[str]:
    from playwright.sync_api import sync_playwright

    product = storage.get(pid)
    if not (product.get("page") or {}).get("sections"):
        raise RuntimeError("먼저 상세페이지 구성을 만들어 주세요.")
    out = storage.product_dir(pid) / "output"
    for old in out.glob("*"):
        if old.suffix in (".jpg", ".png", ".zip"):
            old.unlink()
    full_png = out / "_full.png"
    with sync_playwright() as p:
        browser = _launch(p)
        serve = _serve(pid, product)
        page = browser.new_page(viewport={"width": 860, "height": 1400})
        page.route("**/*", serve)
        page.goto(f"{_HOST}/page", wait_until="networkidle")
        page.evaluate("document.fonts.ready.then(() => true)")
        page.screenshot(path=str(full_png), full_page=True)
        bounds = page.evaluate(
            "Array.from(document.querySelectorAll('section')).map(s => {"
            "const r = s.getBoundingClientRect(); return [r.top + scrollY, r.bottom + scrollY]; })"
        )
        thumbs = []
        for mode in ("scene", "white"):
            tp = browser.new_page(viewport={"width": 1000, "height": 1000})
            tp.route("**/*", serve)
            tp.goto(f"{_HOST}/{mode}", wait_until="networkidle")
            tp.evaluate("document.fonts.ready.then(() => true)")
            path = out / f"_thumb_{mode}.png"
            tp.screenshot(path=str(path))
            thumbs.append(path)
        browser.close()

    files: list[str] = []
    im = Image.open(full_png).convert("RGB")
    split = SPLITS.get(product.get("split"), 2400)
    if split is None and im.height >= 65000:
        full_png.unlink(missing_ok=True)
        raise RuntimeError("상세페이지가 너무 길어 한 장으로 저장할 수 없습니다. 나눠서 저장해 주세요.")
    cuts = _split_points(bounds, im.height, split) if split else [0]
    for i in range(len(cuts) - 1):
        part = im.crop((0, cuts[i], im.width, cuts[i + 1]))
        name = f"상세페이지_{i + 1:02d}.jpg"
        part.save(out / name, quality=92)
        files.append(name)
    if im.height < 65000:  # JPG 최대 높이 제한
        im.save(out / "상세페이지_전체.jpg", quality=90)
        files.append("상세페이지_전체.jpg")
    full_png.unlink(missing_ok=True)

    seen = set()
    for i, t in enumerate(thumbs, 1):
        timg = Image.open(t).convert("RGB")
        t.unlink(missing_ok=True)
        key = timg.tobytes()[:200000]
        if key in seen:
            continue
        seen.add(key)
        name = f"썸네일_{i}.jpg"
        timg.save(out / name, quality=93)
        files.append(name)

    zname = "상세페이지_전체파일.zip"
    with zipfile.ZipFile(out / zname, "w") as z:
        for f in files:
            z.write(out / f, arcname=f)
    files.append(zname)
    storage.update(pid, lambda d: d.__setitem__("outputs", files))
    return files
