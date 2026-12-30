"""fal: Nano Banana / FLUX Kontext 참조 편집, FLUX LoRA 학습·생성."""
import os
import uuid
import zipfile
from pathlib import Path

import fal_client
import httpx

from . import config, storage

# AI 티(광고스러움, 플라스틱 질감)를 줄이기 위한 공통 지시
STYLE = (
    "Photorealistic photo as if taken with a recent smartphone, natural daylight, true-to-life colors, "
    "realistic lived-in but tidy Korean home, correct real-world scale and perspective, straight architectural lines. "
    "No text, no captions, no watermark, no added logos. Not a 3D render, no dramatic studio lighting."
)
FIDELITY = (
    "Keep the product exactly as shown in the product reference images: same shape, structure, color, "
    "material, mesh or transparency, parts and proportions. Do not redesign or embellish it."
)

ASPECT_TO_FLUX_SIZE = {"4:3": "landscape_4_3", "1:1": "square_hd", "3:4": "portrait_4_3", "16:9": "landscape_16_9"}


def _client() -> fal_client.SyncClient:
    key = os.getenv("FAL_KEY")
    if not key:
        raise RuntimeError("fal API 키가 없습니다. 관리자가 넣어야 합니다.")
    return fal_client.SyncClient(key=key)


def fal_url(pid: str, f: dict) -> str:
    """입력 사진을 fal에 한 번만 올리고 URL을 기억."""
    if f.get("fal_url"):
        return f["fal_url"]
    url = _client().upload_file(str(storage.product_dir(pid) / f["path"]))

    def fn(d):
        for x in d["files"]:
            if x["id"] == f["id"]:
                x["fal_url"] = url

    storage.update(pid, fn)
    return url


def _download(url: str, dest: Path) -> None:
    r = httpx.get(url, timeout=180, follow_redirects=True)
    r.raise_for_status()
    dest.write_bytes(r.content)


def _image_urls(result: dict) -> list[str]:
    imgs = result.get("images") or ([result["image"]] if result.get("image") else [])
    return [i["url"] for i in imgs if i.get("url")]


def _run(engine: str, args: dict) -> dict:
    client = _client()
    try:
        return client.subscribe(config.ENDPOINTS[engine], arguments=args)
    except Exception as e:
        # 엔드포인트가 비율 옵션을 받지 않는 경우 한 번만 비율 없이 재시도
        if "aspect_ratio" in args and "aspect" in str(e).lower():
            return client.subscribe(config.ENDPOINTS[engine], arguments={k: v for k, v in args.items() if k != "aspect_ratio"})
        raise


PEOPLE = {
    "none": "No people, no hands and no body parts in the photo.",
    "hand": "Only a person's hands or forearms may appear, naturally using the product. No face.",
    "person": "One ordinary Korean adult uses the product naturally, in a candid moment, not looking at the camera, "
              "no face close-up. Invent this person: do not copy anyone from the reference images.",
}
REF_NOTES = {
    "product": "shows the product",
    "review": "is a customer photo: use it only to see how the real product looks, do not copy its room or people",
    "drawing": "is a technical drawing: use it only for shape and proportions, never draw its lines, numbers or text",
}


def generate_shot(pid: str, scene: dict, room: dict | None, people: str, engine: str) -> str:
    """홍보 사진 한 장: 상품 기준 사진 + 배경 사진(있으면) + 사람(고르면). 저장한 상대경로를 반환."""
    product = storage.get(pid)
    if engine == "flux_lora":
        # 학습한 모델은 참고 사진을 받지 않는다. 배경은 장면 글에 이미 묘사돼 있다
        args = _lora_args(product, f"{scene['prompt']} {PEOPLE[people]}", scene["aspect_ratio"], 1)
        return _save_shot(pid, _run(engine, args))
    refs = storage.refs_of(product, 6 if engine == "nano_banana_2" else 3)
    if not refs:
        raise RuntimeError("상품 사진을 먼저 올려 주세요.")
    notes = [f"Image {i} {REF_NOTES[f['kind']]}." for i, f in enumerate(refs, 1)]
    urls = [fal_url(pid, f) for f in refs]
    if room:
        urls.append(fal_url(pid, room))
        notes.append(f"Image {len(urls)} is the real place: put the product naturally into this place and keep its layout, furniture and light.")
    prompt = f"{' '.join(notes)} Create one new photo. Scene: {scene['prompt']} {PEOPLE[people]} {FIDELITY} {STYLE}"
    return _save_shot(pid, _run(engine, {
        "prompt": prompt, "image_urls": urls, "num_images": 1, "output_format": "png", "aspect_ratio": scene["aspect_ratio"],
    }))


def _lora_args(product: dict, scene: str, aspect: str, n: int) -> dict:
    lora = product.get("lora") or {}
    if lora.get("status") != "ready":
        raise RuntimeError("학습된 모델이 없습니다. 3단계 홍보 사진에서 상품 학습을 먼저 해 주세요.")
    return {
        "prompt": f"{lora['trigger']} product. {scene} {STYLE}",
        "loras": [{"path": lora["url"], "scale": 1.0}],
        "image_size": ASPECT_TO_FLUX_SIZE.get(aspect, "landscape_4_3"),
        "num_images": n,
        "output_format": "png",
    }


def _save_shot(pid: str, result: dict) -> str:
    found = _image_urls(result)
    if not found:
        raise RuntimeError("사진이 만들어지지 않았습니다. 장소나 사람 설정을 바꿔 다시 해 주세요.")
    rel = f"images/shot_{uuid.uuid4().hex[:10]}.png"
    _download(found[0], storage.product_dir(pid) / rel)
    return rel


def generate_section(pid: str, section: dict, n: int = config.CANDIDATES_PER_SECTION) -> list[str]:
    """섹션 한 개의 연출 컷 후보 n장 생성 → 상품 폴더의 images/에 저장, 상대경로 목록 반환."""
    product = storage.get(pid)
    img = section["image"]
    engine = img.get("engine", "nano_banana")
    scene = img.get("prompt", "").strip() or "the product in natural use at home"

    if engine == "flux_lora":
        args = _lora_args(product, f"{scene}.", img.get("aspect_ratio", "4:3"), n)
    else:
        products = storage.files_of(product, "product")[:3]
        if not products:
            raise RuntimeError("상품 사진을 먼저 올려 주세요.")
        urls = [fal_url(pid, f) for f in products]
        room_note = ""
        rooms = storage.files_of(product, "room")
        if img.get("use_room_photo") and rooms:
            room_id = img.get("room_file_id")
            room = next((r for r in rooms if r["id"] == room_id), rooms[0])
            urls.append(fal_url(pid, room))
            room_note = " The last reference image is the real room: place the product naturally in that room and keep the room as it is."
        prompt = (
            f"Scene: {scene}. The first {len(products)} reference image(s) show the product.{room_note} "
            f"{FIDELITY} {STYLE}"
        )
        args = {"prompt": prompt, "image_urls": urls, "num_images": n, "output_format": "png"}
        args["aspect_ratio"] = img.get("aspect_ratio", "4:3")

    result = _run(engine, args)
    saved = []
    pdir = storage.product_dir(pid)
    for url in _image_urls(result):
        rel = f"images/{section['id']}_{uuid.uuid4().hex[:6]}.png"
        _download(url, pdir / rel)
        saved.append(rel)
    if not saved:
        raise RuntimeError("이미지가 생성되지 않았습니다. 장면 설명을 바꿔 다시 시도해 주세요.")
    return saved


def train_lora(pid: str) -> dict:
    """상품 사진으로 FLUX LoRA 학습 (20~60분, 약 $2)."""
    product = storage.get(pid)
    photos = storage.files_of(product, "product")
    if len(photos) < config.LORA_MIN_PHOTOS:
        raise RuntimeError(f"상품 학습에는 여러 각도의 상품 사진이 {config.LORA_MIN_PHOTOS}장 이상(권장 15~30장) 필요합니다.")
    pdir = storage.product_dir(pid)
    zpath = pdir / "output" / "lora_train.zip"
    with zipfile.ZipFile(zpath, "w") as z:
        for f in photos:
            z.write(pdir / f["path"], arcname=Path(f["path"]).name)
    client = _client()
    zurl = client.upload_file(str(zpath))
    trigger = f"PCFT{pid[:6].upper()}"
    result = client.subscribe(
        config.ENDPOINTS["lora_trainer"],
        arguments={"images_data_url": zurl, "trigger_word": trigger, "steps": 1000},
    )
    url = (result.get("diffusers_lora_file") or {}).get("url")
    if not url:
        raise RuntimeError("학습 결과를 받지 못했습니다.")
    return {"status": "ready", "url": url, "trigger": trigger}
