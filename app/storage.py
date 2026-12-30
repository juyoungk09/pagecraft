"""상품 데이터 저장소: data/products/<id>/product.json + 업로드/생성 파일."""
import json
import re
import threading
import time
import uuid
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageOps

from .config import DATA_DIR

PRODUCTS = DATA_DIR / "products"
Image.MAX_IMAGE_PIXELS = 60_000_000  # 이 값의 2배를 넘는 사진은 거절된다
IMAGE_FORMATS = ("JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF")
FILE_KINDS = {
    "product": "상품 사진",
    "room": "배경 사진",
    "drawing": "도안·스펙",
    "review": "리뷰 사진",
    "step": "설치 과정 사진",
}
_locks: dict[str, threading.RLock] = defaultdict(threading.RLock)


def _dir(pid: str) -> Path:
    if not re.fullmatch(r"[a-z0-9]{8,32}", pid):
        raise ValueError("잘못된 상품 ID")
    return PRODUCTS / pid


def product_dir(pid: str) -> Path:
    return _dir(pid)


def _path(pid: str) -> Path:
    return _dir(pid) / "product.json"


def _write(pid: str, data: dict) -> None:
    p = _path(pid)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def create(name: str) -> dict:
    pid = uuid.uuid4().hex[:12]
    d = _dir(pid)
    for sub in ("inputs", "images", "output"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    data = {
        "id": pid,
        "name": name.strip() or "새 상품",
        "created_at": time.time(),
        "description": "",
        "review_text": "",
        "files": [],
        "card": None,
        "shots": [],
        "page": None,
        "lora": None,
        "outputs": [],
    }
    _write(pid, data)
    return data


def get(pid: str) -> dict:
    path = _path(pid)
    with _locks[pid]:  # Windows는 바꿔 쓰는 순간에 읽으면 거절한다
        return json.loads(path.read_text(encoding="utf-8"))


def all_pids() -> list[str]:
    return [p.parent.name for p in PRODUCTS.glob("*/product.json")]


def list_of(pids: list[str]) -> list[dict]:
    items = []
    for pid in pids:
        try:
            d = get(pid)
            cover = next((f["path"] for f in d.get("files", []) if f["kind"] == "product"), None)
            items.append({"id": d["id"], "name": d["name"], "created_at": d["created_at"], "cover": cover})
        except (OSError, ValueError, KeyError):
            continue
    return sorted(items, key=lambda x: -x["created_at"])


def update(pid: str, fn) -> dict:
    """읽기-수정-쓰기를 상품별 잠금 안에서 수행. fn(data)는 data를 직접 수정."""
    with _locks[pid]:
        data = get(pid)
        fn(data)
        _write(pid, data)
        return data


def add_file(pid: str, kind: str, filename: str, raw: bytes) -> dict:
    if kind not in FILE_KINDS:
        raise ValueError("알 수 없는 사진 종류")
    fid = uuid.uuid4().hex[:10]
    # 휴대폰 사진 회전 보정 + 너무 큰 사진은 줄여서 저장
    from io import BytesIO

    im = ImageOps.exif_transpose(Image.open(BytesIO(raw), formats=IMAGE_FORMATS))
    im = im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else im.convert("RGB")
    im.thumbnail((2400, 2400))
    ext = "png" if im.mode == "RGBA" else "jpg"
    rel = f"inputs/{fid}.{ext}"
    dest = _dir(pid) / rel
    im.save(dest, quality=92) if ext == "jpg" else im.save(dest)
    entry = {"id": fid, "kind": kind, "name": filename, "path": rel, "consent": False, "fal_url": None}
    update(pid, lambda d: d["files"].append(entry))
    return entry


def remove_file(pid: str, fid: str) -> None:
    def fn(d):
        for f in d["files"]:
            if f["id"] == fid:
                (_dir(pid) / f["path"]).unlink(missing_ok=True)
        d["files"] = [f for f in d["files"] if f["id"] != fid]

    update(pid, fn)


def files_of(data: dict, kind: str) -> list[dict]:
    return [f for f in data["files"] if f["kind"] == kind]


def refs_of(data: dict, limit: int) -> list[dict]:
    """상품 모양의 기준이 되는 사진. 상품 사진이 먼저, 모자라면 동의받은 리뷰 사진과 도안."""
    reviews = [f for f in files_of(data, "review") if f.get("consent")]
    return (files_of(data, "product") + reviews[:2] + files_of(data, "drawing")[:1])[:limit]


def kept_shots(data: dict) -> list[dict]:
    return [s for s in data.get("shots", []) if s.get("keep")]


def public_file(pid: str, rel: str) -> Path | None:
    """화면에 내줄 수 있는 파일만. product.json이나 다른 폴더는 내주지 않는다."""
    m = re.fullmatch(r"(inputs|images|output)/([^/\\:]+)", rel)
    if not m or m[2].startswith("."):
        return None
    p = _dir(pid) / m[1] / m[2]
    return p if p.is_file() else None


def clear_stuck_training() -> None:
    """학습 중에 서버가 꺼진 상품은 다시 학습할 수 있게 되돌린다."""
    for pid in all_pids():
        try:
            if ((get(pid).get("lora") or {}).get("status")) == "training":
                update(pid, lambda d: d.__setitem__("lora", None))
        except (OSError, ValueError):
            continue
