"""환경 설정. 값은 .env 또는 관리자 페이지에서 바꾼다."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = Path(os.getenv("PAGECRAFT_ENV_FILE", ROOT / ".env"))
load_dotenv(ENV_PATH)

DATA_DIR = Path(os.getenv("PAGECRAFT_DATA", ROOT / "data"))
WEB_DIR = ROOT / "web"
TEMPLATE_DIR = ROOT / "app" / "templates"

CLAUDE_MODEL = os.getenv("PAGECRAFT_CLAUDE_MODEL", "claude-opus-5-5")
CLAUDE_EFFORT = os.getenv("PAGECRAFT_CLAUDE_EFFORT", "medium")

# fal 엔드포인트 (모델이 바뀌면 여기만 수정)
ENDPOINTS = {
    "nano_banana": os.getenv("PAGECRAFT_NANO_BANANA", "fal-ai/nano-banana/edit"),
    "nano_banana_2": os.getenv("PAGECRAFT_NANO_BANANA_2", "fal-ai/nano-banana-2/edit"),
    "flux_kontext": os.getenv("PAGECRAFT_FLUX_KONTEXT", "fal-ai/flux-pro/kontext/multi"),
    "flux_lora": os.getenv("PAGECRAFT_FLUX_LORA", "fal-ai/flux-lora"),
    "lora_trainer": os.getenv("PAGECRAFT_LORA_TRAINER", "fal-ai/flux-lora-fast-training"),
}

# 화면에 보여줄 대략적인 단가 (USD). 실제 청구액은 fal 대시보드 기준.
PRICE_USD = {"nano_banana": 0.039, "nano_banana_2": 0.08, "flux_kontext": 0.04, "flux_lora": 0.035, "lora_train": 2.0}
KRW_PER_USD = 1400

CLOUDFLARE = os.getenv("PAGECRAFT_CLOUDFLARE") == "1"  # Cloudflare 터널 뒤에서만 1. 접속자 IP를 Cloudflare가 알려준 값으로 본다
HTTPS = os.getenv("PAGECRAFT_HTTPS") == "1"  # 인터넷에 올릴 때 1. 로그인 정보를 https에서만 보낸다

MAX_AI_IMAGES = int(os.getenv("PAGECRAFT_MAX_AI_IMAGES", "4"))  # 페이지당 AI 연출 컷 수 제한
CANDIDATES_PER_SECTION = 2
SHOTS_PER_RUN = 12  # 홍보 사진을 한 번에 만들 수 있는 수
MAX_SHOTS = 60  # 상품 하나에 모아 둘 수 있는 홍보 사진 수
LORA_MIN_PHOTOS = 8  # 상품 학습에 필요한 최소 상품 사진 수

# 사용자 한 명이 쓸 수 있는 저장 공간과 서버 자원의 한도
MAX_PRODUCTS = 200
MAX_FILES = 100
MAX_FILE_MB = 25
MAX_UPLOAD_MB = 200  # 한 번에 올리는 전체 크기
MAX_RUNNING_JOBS = 4


def has_keys() -> dict:
    return {
        "anthropic": bool(os.getenv("ANTHROPIC_API_KEY")),
        "fal": bool(os.getenv("FAL_KEY")),
    }


def save_keys(anthropic_key: str | None, fal_key: str | None) -> None:
    """.env에 키를 저장하고 현재 프로세스에도 반영."""
    lines = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.exists() else []
    updates = {}
    if anthropic_key:
        updates["ANTHROPIC_API_KEY"] = anthropic_key.strip()
    if fal_key:
        updates["FAL_KEY"] = fal_key.strip()
    out, seen = [], set()
    for line in lines:
        k = line.split("=", 1)[0].strip()
        if k in updates:
            out.append(f"{k}={updates[k]}")
            seen.add(k)
        else:
            out.append(line)
    out += [f"{k}={v}" for k, v in updates.items() if k not in seen]
    ENV_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.environ.update(updates)
