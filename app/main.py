"""PageCraft 웹 서버."""
import json
import re
import shutil
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

from fastapi import Body, Cookie, Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import accounts, claude_ai, config, imagegen, jobs, render, storage

COOKIE = "pagecraft_session"
app = FastAPI(title="PageCraft", docs_url=None, redoc_url=None, openapi_url=None)
config.DATA_DIR.mkdir(parents=True, exist_ok=True)
storage.PRODUCTS.mkdir(parents=True, exist_ok=True)
accounts.init()
storage.clear_stuck_training()


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        # 다른 사이트가 로그인한 사람 몰래 요청을 보내는 것을 막는다
        origin = request.headers.get("origin")
        if origin is not None and urlparse(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "허용되지 않은 요청입니다."}, 403)
        upload = request.url.path.endswith("/files")
        size = request.headers.get("content-length")
        if size is None and "transfer-encoding" in request.headers:
            return JSONResponse({"detail": "요청 크기를 알 수 없습니다."}, 411)
        if int(size or 0) > (config.MAX_UPLOAD_MB if upload else 1) * 1024 * 1024:
            return JSONResponse({"detail": f"한 번에 {config.MAX_UPLOAD_MB}MB까지 올릴 수 있습니다." if upload else "내용이 너무 깁니다."}, 413)
    res = await call_next(request)
    # 화면 파일이 서로 다른 버전으로 섞이지 않게, 쓰기 전에 항상 새 파일인지 확인시킨다
    res.headers.setdefault("Cache-Control", "no-cache" if request.url.path.startswith("/static/") else "no-store")
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["X-Frame-Options"] = "SAMEORIGIN"
    res.headers["Referrer-Policy"] = "same-origin"
    return res


@app.exception_handler(accounts.AccountError)
def _account_error(_, e):
    return JSONResponse({"detail": str(e)}, 429 if isinstance(e, accounts.LimitError) else 400)


@app.exception_handler(jobs.Busy)
def _busy_error(_, e):
    return JSONResponse({"detail": str(e)}, 409)


app.mount("/static/{version}", StaticFiles(directory=config.WEB_DIR), name="static")


# ---------- 누구인지, 누구 상품인지 ----------

def maybe_user(pagecraft_session: str | None = Cookie(None)) -> dict | None:
    return accounts.session_user(pagecraft_session)


def current(user: dict | None = Depends(maybe_user)) -> dict:
    if not user:
        raise HTTPException(401, "로그인이 풀렸습니다. 새 탭에서 로그인한 뒤 다시 해 주세요.")
    return user


def admin(user: dict = Depends(current)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "관리자만 쓸 수 있습니다.")
    return user


def owned(pid: str, user: dict = Depends(current)) -> dict:
    """주소에 있는 상품이 이 사용자의 것인지 확인하고 상품을 돌려준다. 남의 상품은 없는 것처럼 답한다."""
    if not accounts.owns(pid, user["id"]):
        raise HTTPException(404, "상품을 찾을 수 없습니다.")
    return _get(pid)


def _get(pid: str) -> dict:
    try:
        return storage.get(pid)
    except (ValueError, FileNotFoundError):
        raise HTTPException(404, "상품을 찾을 수 없습니다.")


def _section(product: dict, sid: str) -> dict:
    for s in (product.get("page") or {}).get("sections", []):
        if s["id"] == sid:
            return s
    raise HTTPException(404, "섹션을 찾을 수 없습니다.")


def _normalize_page(page: dict) -> dict:
    for s in page.get("sections", []):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", str(s.get("id") or "")):  # 파일 이름에도 쓰인다
            s["id"] = uuid.uuid4().hex[:8]
        img = s.setdefault("image", {})
        img.setdefault("needed", False)
        if img.get("engine") not in ("nano_banana", "flux_kontext", "flux_lora"):
            img["engine"] = "nano_banana"
        img.setdefault("prompt", "")
        img.setdefault("use_room_photo", False)
        img.setdefault("aspect_ratio", "4:3")
        img.setdefault("candidates", [])
        img.setdefault("selected", None)
        s.setdefault("items", [])
        for k in ("title", "subtitle", "body"):
            s.setdefault(k, "")
    page.setdefault("thumbnail_badges", [])
    return page


# ---------- 화면 ----------

def _page(name: str) -> HTMLResponse:
    """화면 파일 주소에 버전을 넣는다. 중간 캐시가 있어도 업데이트하면 새 파일을 받는다."""
    version = max(f.stat().st_mtime_ns for f in config.WEB_DIR.iterdir() if f.is_file())
    html = (config.WEB_DIR / name).read_text(encoding="utf-8")
    return HTMLResponse(html.replace('"/static/', f'"/static/{version:x}/'))


@app.get("/")
def index(user: dict | None = Depends(maybe_user)):
    return _page("index.html") if user else RedirectResponse("/login", 303)


@app.get("/login")
def login_page(user: dict | None = Depends(maybe_user)):
    return RedirectResponse("/", 303) if user else _page("login.html")


@app.get("/admin")
def admin_page(user: dict | None = Depends(maybe_user)):
    if not user:
        return RedirectResponse("/login", 303)
    return _page("admin.html") if user["role"] == "admin" else RedirectResponse("/", 303)


@app.get("/files/products/{pid}/{rel:path}")
def product_file(pid: str, rel: str, _: dict = Depends(owned)):
    f = storage.public_file(pid, rel)
    if not f:
        raise HTTPException(404, "파일을 찾을 수 없습니다.")
    keep = "no-cache" if rel.startswith("output/") else "max-age=3600"
    return FileResponse(f, headers={"Cache-Control": f"private, {keep}"})


# ---------- 로그인 ----------

def _ip(request: Request) -> str:
    if config.CLOUDFLARE and request.headers.get("cf-connecting-ip"):
        return request.headers["cf-connecting-ip"]
    return request.client.host if request.client else "?"


def _sign_in(response: Response, uid: int) -> None:
    response.set_cookie(COOKIE, accounts.open_session(uid), max_age=accounts.SESSION_DAYS * 86400,
                        httponly=True, samesite="lax", secure=config.HTTPS)


@app.get("/api/auth/state")
def auth_state():
    return {"setup": accounts.needs_setup(), "signup": accounts.get_settings()["signup"]}


@app.post("/api/auth/setup")
def auth_setup(request: Request, response: Response, email: str = Body(...), password: str = Body(...), code: str = Body(...)):
    accounts.throttle("setup", 10, 600)
    _sign_in(response, accounts.create_admin(email, password, code, storage.all_pids()))
    return {"status": "active"}


@app.post("/api/auth/signup")
def auth_signup(request: Request, response: Response, email: str = Body(...), password: str = Body(...)):
    accounts.throttle(f"signup {_ip(request)}", 10, 3600)
    uid, status = accounts.signup(email, password)
    if status == "active":
        _sign_in(response, uid)
    return {"status": status}


@app.post("/api/auth/login")
def auth_login(request: Request, response: Response, email: str = Body(...), password: str = Body(...)):
    who = email.strip().lower()[:200]
    accounts.throttle(f"ip {_ip(request)}", 40, 600)
    accounts.throttle(f"login {_ip(request)} {who}", 8, 600)
    _sign_in(response, accounts.login(email, password))
    accounts.forgive(f"login {_ip(request)} {who}")
    return {"status": "active"}


@app.post("/api/auth/logout")
def auth_logout(response: Response, pagecraft_session: str | None = Cookie(None)):
    if pagecraft_session:
        accounts.close_session(pagecraft_session)
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.post("/api/auth/password")
def auth_password(response: Response, old: str = Body(...), new: str = Body(...), user: dict = Depends(current)):
    accounts.throttle(f"password {user['id']}", 8, 600)
    accounts.change_password(user["id"], old, new)
    _sign_in(response, user["id"])  # 다른 기기는 모두 로그아웃된다
    return {"ok": True}


@app.get("/api/me")
def me(user: dict = Depends(current)):
    return {**user, "usage": accounts.usage(user["id"])}


@app.get("/api/settings")
def get_settings(user: dict = Depends(current)):
    return {
        "keys": config.has_keys(),
        "price_krw": {k: round(v * config.KRW_PER_USD) for k, v in config.PRICE_USD.items()},
        "candidates": config.CANDIDATES_PER_SECTION,
        "file_kinds": storage.FILE_KINDS,
        "type_labels": render.TYPE_LABELS,
    }


# ---------- 관리자 ----------

@app.get("/api/admin")
def admin_overview(_: dict = Depends(admin)):
    return {"users": accounts.all_users(), "settings": accounts.get_settings(), "keys": config.has_keys(),
            "kinds": {k: {"label": v, "unit": accounts.UNITS[k]} for k, v in accounts.KINDS.items()}}


@app.patch("/api/admin/users/{uid}")
def admin_user(uid: int, status: str | None = Body(None), limits: dict | None = Body(None), _: dict = Depends(admin)):
    accounts.update_user(uid, status, limits)
    return {"ok": True}


@app.post("/api/admin/users/{uid}/password")
def admin_reset_password(uid: int, _: dict = Depends(admin)):
    return {"password": accounts.reset_password(uid)}


@app.post("/api/admin/settings")
def admin_settings(signup: str = Body(...), limits: dict = Body(...), _: dict = Depends(admin)):
    accounts.save_settings(signup, limits)
    return {"ok": True}


@app.post("/api/admin/keys")
def admin_keys(anthropic_key: str | None = Body(None), fal_key: str | None = Body(None), _: dict = Depends(admin)):
    if any(re.search(r"\s", (k or "").strip()) for k in (anthropic_key, fal_key)):
        raise HTTPException(400, "API 키에 빈칸이 들어 있습니다.")
    config.save_keys(anthropic_key, fal_key)
    return {"keys": config.has_keys()}


# ---------- 상품 ----------

@app.get("/api/products")
def list_products(user: dict = Depends(current)):
    return storage.list_of(accounts.pids_of(user["id"]))


@app.post("/api/products")
def create_product(name: str = Body(..., embed=True), user: dict = Depends(current)):
    p = storage.create(name[:100])
    try:
        accounts.own(p["id"], user["id"], config.MAX_PRODUCTS)
    except Exception:
        shutil.rmtree(storage.product_dir(p["id"]))
        raise
    return p


def _delete(pid: str) -> None:
    accounts.disown(pid)
    shutil.rmtree(storage.product_dir(pid), ignore_errors=True)


@app.post("/api/products/delete")
def delete_products(ids: list[str] = Body(..., embed=True), user: dict = Depends(current)):
    """여러 상품을 한 번에 삭제. 작업 중인 상품은 남긴다."""
    mine = [pid for pid in accounts.pids_of(user["id"]) if pid in set(ids)]
    busy = [pid for pid in mine if jobs.busy(pid)]
    for pid in mine:
        if pid not in busy:
            _delete(pid)
    return {"deleted": len(mine) - len(busy), "busy": len(busy)}


@app.get("/api/products/{pid}")
def get_product(product: dict = Depends(owned)):
    return product


TEXT_MAX = {"name": 100, "description": 20000, "review_text": 30000}


@app.patch("/api/products/{pid}")
def patch_product(pid: str, patch: dict = Body(...), _: dict = Depends(owned)):
    for k, v in patch.items():
        if k in TEXT_MAX and (not isinstance(v, str) or len(v) > TEXT_MAX[k]):
            raise HTTPException(400, f"글이 너무 깁니다. {TEXT_MAX[k]:,}자까지 쓸 수 있습니다.")
        if k in ("card", "page") and v is not None and not isinstance(v, dict):
            raise HTTPException(400, "저장할 내용이 올바르지 않습니다.")
        if k == "card" and len(json.dumps(v, ensure_ascii=False)) > 60000:
            raise HTTPException(400, "상품 정보가 너무 깁니다.")
        if k == "page" and v:
            sections = v.get("sections")
            if not isinstance(sections, list) or len(sections) > 40 or not all(
                    isinstance(s, dict) and isinstance(s.get("image", {}), dict) for s in sections):
                raise HTTPException(400, "섹션은 40개까지 만들 수 있습니다.")

    def fn(d):
        for k, v in patch.items():
            if k not in TEXT_MAX and k not in ("card", "page"):
                continue
            if k == "page" and v is not None:
                # 생성된 이미지 목록과 선택은 서버 값이 기준 (편집 중에 생성이 끝나도 덮어쓰지 않게)
                old = {s["id"]: s.get("image", {}) for s in (d.get("page") or {}).get("sections", [])}
                for s in v.get("sections", []):
                    img = s.setdefault("image", {})
                    was = old.get(s.get("id"), {}) if isinstance(s.get("id"), str) else {}
                    img["candidates"] = was.get("candidates", [])
                    img["selected"] = was.get("selected")
                v = _normalize_page(v)
            d[k] = v

    return storage.update(pid, fn)


@app.delete("/api/products/{pid}")
def delete_product(pid: str, _: dict = Depends(owned)):
    if jobs.busy(pid):
        raise HTTPException(409, "작업 중인 상품입니다. 끝난 뒤 삭제해 주세요.")
    _delete(pid)
    return {"ok": True}


@app.post("/api/products/{pid}/files")
def upload_files(pid: str, kind: str = Form(...), files: list[UploadFile] = File(...), product: dict = Depends(owned)):
    if len(product["files"]) + len(files) > config.MAX_FILES:
        raise HTTPException(400, f"사진은 상품마다 {config.MAX_FILES}장까지 올릴 수 있습니다.")
    added = []
    for f in files:
        if (f.size or 0) > config.MAX_FILE_MB * 1024 * 1024:
            raise HTTPException(400, f"사진 한 장은 {config.MAX_FILE_MB}MB까지 올릴 수 있습니다: {f.filename}")
        if kind not in storage.FILE_KINDS:
            raise HTTPException(400, "알 수 없는 사진 종류입니다.")
        try:
            added.append(storage.add_file(pid, kind, f.filename or "photo", f.file.read()))
        except Exception:
            raise HTTPException(400, f"사진을 읽을 수 없습니다: {f.filename}")
    return added


@app.patch("/api/products/{pid}/files/{fid}")
def patch_file(pid: str, fid: str, consent: bool = Body(..., embed=True), _: dict = Depends(owned)):
    def fn(d):
        for f in d["files"]:
            if f["id"] == fid:
                f["consent"] = consent

    return storage.update(pid, fn)


@app.delete("/api/products/{pid}/files/{fid}")
def delete_file(pid: str, fid: str, _: dict = Depends(owned)):
    storage.remove_file(pid, fid)
    return _get(pid)


# ---------- AI 작업 ----------

def _need(key: str):
    if not config.has_keys()[key]:
        raise HTTPException(400, "AI 연결 준비가 아직 안 됐습니다. 관리자가 API 키를 넣어야 합니다.")


def _charged(pid: str, user: dict, use: str, n: int, kind: str, label: str, work) -> dict:
    """횟수 n을 먼저 빼고 작업을 시작한다. work(job, spent)는 실제로 쓴 만큼 spent(수)를 부른다."""
    ticket = accounts.reserve(user["id"], use, n)
    used = []

    def run(job):
        try:
            work(job, used.append)
        finally:
            accounts.settle(ticket, sum(used))

    try:
        return jobs.submit(pid, user["id"], kind, label, run)
    except BaseException:
        accounts.settle(ticket, 0)
        raise


@app.post("/api/products/{pid}/analyze")
def analyze(pid: str, user: dict = Depends(current), product: dict = Depends(owned)):
    _need("anthropic")
    if not product["files"] and not product["description"]:
        raise HTTPException(400, "사진이나 설명을 먼저 넣어 주세요.")

    def work(job, spent):
        job["message"] = "사진과 설명을 읽는 중…"
        card = claude_ai.analyze(storage.product_dir(pid), storage.get(pid))
        spent(1)
        storage.update(pid, lambda d: d.__setitem__("card", card))

    return _charged(pid, user, "analyze", 1, "analyze", "상품 분석", work)


@app.post("/api/products/{pid}/plan")
def plan(pid: str, user: dict = Depends(current), product: dict = Depends(owned)):
    _need("anthropic")
    if not product.get("card"):
        raise HTTPException(400, "상품 분석을 먼저 해 주세요.")

    def work(job, spent):
        job["message"] = "상세페이지 구성과 문구를 쓰는 중…"
        page = _normalize_page(claude_ai.plan(storage.product_dir(pid), storage.get(pid)))
        spent(1)
        storage.update(pid, lambda d: d.__setitem__("page", page))

    return _charged(pid, user, "plan", 1, "plan", "상세페이지 구성", work)


def _generate_one(pid: str, sid: str) -> int:
    section = _section(storage.get(pid), sid)
    saved = imagegen.generate_section(pid, section)

    def fn(d):
        s = _section(d, sid)
        s["image"]["candidates"] = s["image"].get("candidates", []) + saved
        if not s["image"].get("selected"):
            s["image"]["selected"] = saved[0]

    try:
        storage.update(pid, fn)
    except HTTPException:  # 만드는 동안 섹션을 지운 경우
        pass
    return len(saved)


@app.post("/api/products/{pid}/sections/{sid}/generate")
def generate(pid: str, sid: str, user: dict = Depends(current), product: dict = Depends(owned)):
    _need("fal")
    s = _section(product, sid)

    def work(job, spent):
        job["message"] = "이미지를 만드는 중… (30초~1분)"
        spent(_generate_one(pid, sid))

    return _charged(pid, user, "image", config.CANDIDATES_PER_SECTION, f"gen:{sid}", f"이미지 생성: {s['title'][:16]}", work)


@app.post("/api/products/{pid}/generate_all")
def generate_all(pid: str, user: dict = Depends(current), product: dict = Depends(owned)):
    _need("fal")
    targets = [s["id"] for s in (product.get("page") or {}).get("sections", [])
               if s["image"].get("needed") and not s["image"].get("candidates")]
    if not targets:
        raise HTTPException(400, "새로 만들 이미지가 없습니다.")

    def work(job, spent):
        job["message"] = f"이미지 {len(targets)}개 섹션을 동시에 만드는 중…"
        errors = []
        with ThreadPoolExecutor(max_workers=4) as ex:
            for sid, fut in [(sid, ex.submit(_generate_one, pid, sid)) for sid in targets]:
                try:
                    spent(fut.result())
                except Exception as e:
                    errors.append(jobs.friendly_error(e))
        if errors:
            raise RuntimeError(f"{len(errors)}개 실패: {errors[0]}")

    return _charged(pid, user, "image", len(targets) * config.CANDIDATES_PER_SECTION, "generate_all", "이미지 모두 생성", work)


@app.post("/api/products/{pid}/sections/{sid}/select")
def select_image(pid: str, sid: str, path: str | None = Body(None, embed=True), _: dict = Depends(owned)):
    if path is not None and (path.startswith("output/") or not storage.public_file(pid, path)):
        raise HTTPException(400, "사진을 찾을 수 없습니다.")

    def fn(d):
        _section(d, sid)["image"]["selected"] = path

    return storage.update(pid, fn)


@app.post("/api/products/{pid}/lora")
def train_lora(pid: str, user: dict = Depends(current), _: dict = Depends(owned)):
    _need("fal")

    def work(job, spent):
        job["message"] = "상품 학습 중… (20~60분, 창을 닫지 마세요)"
        storage.update(pid, lambda d: d.__setitem__("lora", {"status": "training"}))
        try:
            lora = imagegen.train_lora(pid)
            spent(1)
        except Exception:
            storage.update(pid, lambda d: d.__setitem__("lora", None))
            raise
        storage.update(pid, lambda d: d.__setitem__("lora", lora))

    return _charged(pid, user, "lora", 1, "lora", "상품 학습(LoRA)", work)


@app.get("/api/products/{pid}/jobs")
def product_jobs(pid: str, _: dict = Depends(owned)):
    return jobs.for_product(pid)


# ---------- 미리보기 / 내보내기 ----------

@app.get("/api/products/{pid}/preview", response_class=HTMLResponse)
def preview(export: int = 0, product: dict = Depends(owned)):
    return render.page_html(product, export=bool(export))


@app.get("/api/products/{pid}/thumb", response_class=HTMLResponse)
def thumb(mode: str = "scene", product: dict = Depends(owned)):
    return render.thumb_html(product, mode)


@app.post("/api/products/{pid}/export")
def export(pid: str, user: dict = Depends(current), _: dict = Depends(owned)):

    def work(job):
        job["message"] = "이미지로 저장하는 중…"
        render.export(pid)

    return jobs.submit(pid, user["id"], "export", "이미지로 저장", work)
