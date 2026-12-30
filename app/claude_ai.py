"""Claude: 상품 분석(상품 카드)과 상세페이지 기획·문구."""
import base64
import json
from io import BytesIO
from pathlib import Path

import anthropic
from PIL import Image, ImageOps

from . import config, storage

# ---------- JSON 스키마 ----------

def _obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def _arr(item: dict) -> dict:
    return {"type": "array", "items": item}


S = {"type": "string"}
PAIR = _obj({"title": S, "detail": S})

CARD_SCHEMA = _obj({
    "name": S,
    "category": S,
    "one_line": S,
    "target_customers": _arr(S),
    "problems_solved": _arr(S),
    "key_benefits": _arr(PAIR),
    "how_it_works": _arr(PAIR),
    "install_steps": _arr(PAIR),
    "specs": _arr(_obj({"label": S, "value": S})),
    "size_options": _arr(_obj({"name": S, "size": S, "note": S})),
    "materials": _arr(S),
    "package_contents": _arr(S),
    "use_scenes": _arr(S),
    "review_highlights": _arr(_obj({"quote": S, "point": S})),
    "cautions": _arr(S),
    "needs_confirmation": _arr(S),
})

SECTION_TYPES = ["hero", "problem", "benefits", "scene", "how_it_works", "install_steps",
                 "specs", "sizes", "reviews", "faq", "notice"]

PHOTO_SECTIONS = ("hero", "problem", "benefits", "scene", "how_it_works")  # 큰 사진이 들어가는 섹션

SCENES_SCHEMA = _obj({"scenes": _arr(_obj({
    "label": S,
    "prompt": S,
    "aspect_ratio": {"type": "string", "enum": ["4:3", "1:1", "3:4"]},
}))})

COMPARE_SCHEMA = _obj({"results": _arr(_obj({
    "photo": {"type": "integer"},
    "match": {"type": "string", "enum": ["same", "minor", "different"]},
    "issues": _arr(S),
}))})

PAGE_SCHEMA = _obj({
    "thumbnail_badges": _arr(S),
    "sections": _arr(_obj({
        "type": {"type": "string", "enum": SECTION_TYPES},
        "title": S,
        "subtitle": S,
        "body": S,
        "items": _arr(PAIR),
        "image": _obj({
            "needed": {"type": "boolean"},
            "photo": {"type": "integer"},
            "engine": {"type": "string", "enum": ["nano_banana", "flux_kontext"]},
            "prompt": S,
            "use_room_photo": {"type": "boolean"},
            "aspect_ratio": {"type": "string", "enum": ["4:3", "1:1", "3:4", "16:9"]},
        }),
    })),
})

# ---------- 프롬프트 ----------

ANALYZE_SYSTEM = """너는 한국 온라인 쇼핑몰(스마트스토어·쿠팡) 상세페이지 기획자다.
판매자가 준 상품 사진, 도안·스펙 이미지, 리뷰 사진, 설명과 리뷰 글을 보고 '상품 카드'를 만든다.

규칙
- 자료에서 확인되는 사실만 쓴다. 치수, 재질, 수치, 인증, 효과 수치는 자료에 있을 때만 쓴다.
- 추측이 필요한 내용은 쓰지 말고 needs_confirmation에 판매자에게 물을 질문으로 남긴다.
- how_it_works: 작동 원리가 구매 결정에 중요한 상품(예: 하수구 트랩의 냄새·벌레 차단 구조, 방풍 비닐의 외풍 차단)이면 2~4단계로 쓴다. 아니면 빈 배열.
- install_steps: 설치·사용 순서가 있으면 3~5단계로 쓴다.
- review_highlights: 리뷰 원문을 짧게 그대로 인용하고(quote), 그 리뷰가 보여주는 장점(point)을 붙인다. 리뷰를 지어내지 않는다.
- 해당 없는 항목은 빈 배열이나 빈 문자열로 둔다.
- 간결한 한국어로 쓴다."""

PLAN_SYSTEM = """너는 한국 온라인 쇼핑몰 상세페이지 기획자이자 카피라이터다.
상품 카드를 바탕으로 폭 860px 세로형 상세페이지의 섹션 구성과 문구를 만든다.

구성
- 섹션은 6~10개. 반드시 hero로 시작하고 notice로 끝낸다.
- 작동 원리가 중요하면 how_it_works, 설치형이면 install_steps, 사이즈 옵션이 있으면 sizes, 스펙이 있으면 specs를 넣는다.
- 리뷰 인용이 있으면 reviews를 넣는다. faq는 구매 전에 자주 물을 만한 질문 3~5개(items의 title=질문, detail=답변).
- specs, sizes, reviews 섹션의 items는 빈 배열로 둔다(상품 카드 데이터를 그대로 표시한다).
- how_it_works, install_steps 섹션의 items에는 단계별 title/detail을 넣는다.
- problem 섹션 items: 고객이 겪는 불편(title)과 짧은 설명(detail).
- benefits 섹션 items: 장점 2~4개.

문구 규칙
- 짧고 구체적으로. 한 문장은 30자 안팎. title은 두 줄을 넘지 않게.
- 근거 없는 수치나 최상급, 단정 표현 금지: "100% 차단", "완벽", "최고", "영구", "무조건" 등.
- 의학적 효능, 건강 개선 표현 금지. 표시광고법을 지킨다.
- 상품 카드에 없는 사실(치수, 인증, 수치)을 만들지 않는다.

이미지 규칙 (AI 연출 컷)
- image.needed는 실제 사용 장면이 필요한 hero, scene, 필요하면 benefits나 problem에만 true. 페이지 전체에서 최대 {max_images}개.
- image.prompt는 영어로, 장면·공간·구도·시간대만 구체적으로 묘사한다(예: a bedroom in a Korean apartment, morning daylight from the window, the product set up on a queen bed).
- 상품 외형은 묘사하지 말고 "the product from the reference images"라고만 지칭한다.
- 광고 같은 극적인 조명, 과장된 연출, 사람 얼굴 클로즈업, 화면 속 글자는 넣지 않는다.
- 판매자가 공간 사진을 줬고 그 공간이 장면에 맞으면 use_room_photo=true.
- engine은 기본 nano_banana. image.needed가 false여도 prompt는 빈 문자열로 둔다.
- thumbnail_badges: 썸네일에 올릴 짧은 배지 문구 0~3개(각 8자 이내, 과장 금지)."""


PHOTO_RULES = """

이번에는 판매자가 고른 홍보 사진이 있다. 위의 이미지 규칙 대신 아래를 따른다.
- [홍보 사진 N]을 직접 보고, 그 사진에 실제로 보이는 장면에 맞춰 섹션 순서와 문구를 쓴다. 사진에 없는 것을 보인다고 쓰지 않는다.
- image.photo에 쓸 사진 번호 N을 넣는다. 사진이 없는 섹션은 0. 같은 사진을 두 번 쓰지 않는다.
- 사진은 hero, problem, benefits, scene, how_it_works 섹션에만 넣는다. 상품이 가장 잘 보이는 사진을 hero에 쓴다.
- 고른 사진은 되도록 모두 쓴다. 섹션이 모자라면 scene 섹션을 더 만든다(이때는 섹션 14개까지 가능).
- image.needed는 모두 false, image.prompt는 빈 문자열로 둔다."""

SCENE_SYSTEM = """너는 한국 온라인 쇼핑몰의 상품 사진을 기획하는 사진 감독이다.
상품 사진과 상품 정보를 보고, 서로 다른 홍보 사진 장면을 요청한 수만큼 만든다.

규칙
- 장면마다 거리(전체, 중간, 가까이), 각도, 시간대, 쓰는 순간을 다르게 한다. 첫 장면은 상품 전체가 잘 보이게 한다.
- 상품을 실제로 쓰는 자연스러운 상황만 만든다. 상품 정보에 없는 기능이나 효과를 보여주지 않는다.
- 상품 크기가 주변 물건과 맞아야 한다.
- 장면마다 쓸 배경 사진이 정해져 있으면 그 공간에 실제로 있는 것만으로 장면을 만든다.
- 판매자가 정한 상품 위치와 사람 설정을 지킨다.
- label: 한국어 12자 이내의 장면 이름.
- prompt: 영어 2~3문장. 장소, 상품 위치, 구도, 빛만 쓴다. 상품 외형은 묘사하지 말고 "the product"라고만 쓴다. 화면 속 글자는 넣지 않는다."""

COMPARE_SYSTEM = """너는 쇼핑몰 상품 사진 검수자다. [원본]은 실제 상품이고, [사진 N]은 AI가 만든 사진이다.
사진마다 상품이 원본과 같은지 비교한다.

- 모양, 색, 재질, 부품 수와 위치, 무늬, 비율, 주변과 비교한 크기를 본다. 배경, 조명, 각도 차이는 무시한다.
- same: 다른 점을 찾지 못함. minor: 자세히 봐야 아는 차이. different: 손님이 다른 상품으로 볼 수 있는 차이.
- 잘 보이지 않아 확신할 수 없으면 same으로 하지 말고 minor로 하고, 무엇을 확인해야 하는지 쓴다.
- 손가락이나 물건이 이상하게 그려졌으면 그것도 쓴다.
- issues: 다른 점을 한국어로 짧게, 사진마다 3개까지. 같으면 빈 배열."""


# ---------- 호출 ----------

def _client() -> anthropic.Anthropic:
    return anthropic.Anthropic()  # ANTHROPIC_API_KEY 환경 변수 사용


def _image_block(path: Path, max_side: int = 1568) -> dict:
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    im.thumbnail((max_side, max_side))
    buf = BytesIO()
    im.save(buf, "JPEG", quality=88)
    return {
        "type": "image",
        "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()},
    }


def _call(system: str, content: list, schema: dict) -> dict:
    params = dict(
        model=config.CLAUDE_MODEL,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": content}],
        thinking={"type": "adaptive"},
        output_config={"effort": config.CLAUDE_EFFORT, "format": {"type": "json_schema", "schema": schema}},
    )
    client = _client()
    try:
        # 안전 분류기 거절 시 다른 모델로 자동 재시도
        resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **params)
    except TypeError:  # 구버전 SDK
        resp = client.messages.create(**params)
    if resp.stop_reason == "refusal":
        raise RuntimeError("AI가 이 요청을 처리하지 않았습니다. 설명 문구를 바꿔 다시 시도해 주세요.")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError("응답이 너무 길어 중간에 끊겼습니다. 다시 시도해 주세요.")
    text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    return json.loads(text)


def analyze(pdir: Path, product: dict) -> dict:
    content: list = []
    labels = {"product": "상품 사진", "drawing": "도안·스펙", "review": "리뷰 사진", "step": "설치 과정 사진"}
    limits = {"product": 6, "drawing": 4, "review": 6, "step": 5}
    for kind, label in labels.items():
        files = [f for f in product["files"] if f["kind"] == kind][: limits[kind]]
        for i, f in enumerate(files, 1):
            content.append({"type": "text", "text": f"[{label} {i}]"})
            content.append(_image_block(pdir / f["path"]))
    content.append({
        "type": "text",
        "text": (
            f"상품명: {product['name']}\n\n"
            f"판매자 설명:\n{product['description'] or '(없음)'}\n\n"
            f"리뷰 글:\n{product['review_text'] or '(없음)'}\n\n"
            "위 자료로 상품 카드를 만들어 주세요."
        ),
    })
    return _call(ANALYZE_SYSTEM, content, CARD_SCHEMA)


def plan(pdir: Path, product: dict) -> dict:
    content: list = []
    for f in [f for f in product["files"] if f["kind"] == "product"][:2]:
        content.append(_image_block(pdir / f["path"], 1024))
    kinds = {k: sum(1 for f in product["files"] if f["kind"] == k) for k in ("room", "step", "review")}
    shots = storage.kept_shots(product)[: config.SHOTS_PER_RUN]
    for i, s in enumerate(shots, 1):
        content.append({"type": "text", "text": f"[홍보 사진 {i}] {s['label']}"})
        content.append(_image_block(pdir / s["path"], 1024))
    content.append({
        "type": "text",
        "text": (
            "상품 카드(판매자가 확인한 내용):\n"
            + json.dumps(product["card"], ensure_ascii=False, indent=2)
            + f"\n\n판매자가 올린 사진 수: 공간 사진 {kinds['room']}장, 설치 과정 사진 {kinds['step']}장, "
            f"사용 동의 받은 리뷰 사진 {sum(1 for f in product['files'] if f['kind'] == 'review' and f['consent'])}장\n"
            f"추가 설명: {product['description'] or '(없음)'}\n\n상세페이지 구성과 문구를 만들어 주세요."
        ),
    })
    system = PLAN_SYSTEM.replace("{max_images}", str(config.MAX_AI_IMAGES))
    page = _call(system + (PHOTO_RULES if shots else ""), content, PAGE_SCHEMA)
    if shots:
        return _place_shots(page, shots)
    for s in page["sections"]:
        s["image"].pop("photo", None)
    # AI 이미지 개수 상한 강제
    used = 0
    for s in page["sections"]:
        img = s["image"]
        if img["needed"]:
            used += 1
            if used > config.MAX_AI_IMAGES:
                img["needed"] = False
    return page


def _place_shots(page: dict, shots: list[dict]) -> dict:
    """AI가 적은 사진 번호를 실제 파일로 바꾼다. 없는 번호와 겹치는 번호는 버린다."""
    used = set()
    for s in page["sections"]:
        img, n = s["image"], s["image"].pop("photo", 0)
        ok = s["type"] in PHOTO_SECTIONS and 1 <= n <= len(shots) and n not in used
        img["needed"] = ok
        img["prompt"] = ""
        img["selected"] = shots[n - 1]["path"] if ok else None
        if ok:
            used.add(n)
    return page


PEOPLE_KO = {"none": "사람 없음", "hand": "손만 나옴", "person": "사람 한 명이 나옴"}


def scenes(pdir: Path, product: dict, rooms: list[dict], n: int, people: str, place: str, words_only: bool = False) -> list[dict]:
    """홍보 사진 n장의 장면. 배경 사진이 있으면 k번째 장면은 rooms[k % len(rooms)]를 쓴다.
    words_only: 사진을 만드는 모델이 배경 사진을 보지 못하므로 글로 묘사한다."""
    content: list = []
    for f in storage.refs_of(product, 4):
        content.append({"type": "text", "text": "[도안]" if f["kind"] == "drawing" else "[상품]"})
        content.append(_image_block(pdir / f["path"], 1024))
    for i, r in enumerate(rooms, 1):
        content.append({"type": "text", "text": f"[배경 {i}]"})
        content.append(_image_block(pdir / r["path"], 1024))
    order = ", ".join(f"장면 {k + 1}은 배경 {k % len(rooms) + 1}" for k in range(n)) if rooms else "배경 사진 없음. 한국 가정집에 어울리는 곳으로 정한다"
    if rooms and words_only:
        order += ". 사진을 만드는 AI는 배경 사진을 볼 수 없다. prompt에 그 공간의 가구, 색, 재질, 창과 빛을 구체적으로 묘사한다"
    content.append({"type": "text", "text": (
        f"장면 수: {n}\n배경: {order}\n사람: {PEOPLE_KO[people]}\n상품 위치: {place or '알아서 정한다'}\n\n"
        f"상품 정보:\n{json.dumps(product['card'], ensure_ascii=False)}"
    )})
    out = _call(SCENE_SYSTEM, content, SCENES_SCHEMA)["scenes"]
    if not out:
        raise RuntimeError("장면을 정하지 못했습니다. 다시 시도해 주세요.")
    return [out[k % len(out)] for k in range(n)]


def compare(pdir: Path, product: dict, paths: list[str]) -> list[dict]:
    """만든 사진 속 상품을 원본과 비교한다. paths와 같은 순서로 돌려준다."""
    content: list = []
    for f in storage.refs_of(product, 4):
        content.append({"type": "text", "text": "[원본 도안]" if f["kind"] == "drawing" else "[원본]"})
        content.append(_image_block(pdir / f["path"]))
    for i, p in enumerate(paths, 1):
        content.append({"type": "text", "text": f"[사진 {i}]"})
        content.append(_image_block(pdir / p))
    content.append({"type": "text", "text": f"사진 {len(paths)}장을 모두 비교해 주세요."})
    got = {r["photo"]: r for r in _call(COMPARE_SYSTEM, content, COMPARE_SCHEMA)["results"]}
    none = {"match": "unknown", "issues": []}
    return [{"match": got[i]["match"], "issues": got[i]["issues"][:3]} if i in got else none for i in range(1, len(paths) + 1)]
