"""오래 걸리는 작업(AI 호출, 이미지 생성, 내보내기)을 백그라운드 스레드로 실행."""
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor

from .config import MAX_RUNNING_JOBS

_pool = ThreadPoolExecutor(max_workers=16)
_lock = threading.Lock()
JOBS: dict[str, dict] = {}


class Busy(Exception):
    """화면에 그대로 보여줄 메시지."""


def submit(pid: str, uid: int, kind: str, label: str, fn) -> dict:
    job = {
        "id": uuid.uuid4().hex[:10],
        "pid": pid,
        "uid": uid,
        "kind": kind,
        "label": label,
        "status": "running",
        "message": "",
        "created": time.time(),
    }
    with _lock:
        for k in [k for k, j in JOBS.items() if j["status"] != "running" and j["created"] < time.time() - 7200]:
            del JOBS[k]
        live = [j for j in JOBS.values() if j["status"] == "running"]
        if any(j["pid"] == pid and j["kind"] == kind for j in live):
            raise Busy("이미 하고 있는 작업입니다.")
        if sum(j["uid"] == uid for j in live) >= MAX_RUNNING_JOBS:
            raise Busy(f"한 번에 {MAX_RUNNING_JOBS}개까지 작업할 수 있습니다. 끝난 뒤 다시 해 주세요.")
        JOBS[job["id"]] = job

    def run():
        try:
            fn(job)
            job["status"] = "done"
        except Exception as e:  # 화면에 그대로 보여줄 메시지
            traceback.print_exc()
            job["status"] = "error"
            job["message"] = friendly_error(e)

    _pool.submit(run)
    return job


def for_product(pid: str) -> list[dict]:
    cutoff = time.time() - 3600
    with _lock:
        return sorted(
            (j for j in JOBS.values() if j["pid"] == pid and j["created"] > cutoff),
            key=lambda j: -j["created"],
        )


def busy(pid: str) -> bool:
    with _lock:
        return any(j["pid"] == pid and j["status"] == "running" for j in JOBS.values())


def friendly_error(e: Exception) -> str:
    msg = str(e) or e.__class__.__name__
    low = msg.lower()
    if "api_key" in low or "authentication" in low or "401" in low or "unauthorized" in low:
        return "AI 연결에 문제가 있습니다. 관리자가 API 키를 확인해야 합니다."
    if "credit" in low or "balance" in low or "402" in low or "insufficient" in low:
        return "서비스의 AI 잔액이 부족합니다. 관리자가 충전해야 합니다."
    if "429" in low or "rate limit" in low or "rate_limit" in low:
        return "요청이 많아 잠시 막혔습니다. 1분 뒤 다시 시도해 주세요."
    # 직접 쓴 안내(RuntimeError)만 그대로 보여주고, 나머지 자세한 내용은 서버 기록에만 남긴다
    return msg[:300] if type(e) is RuntimeError else "작업하다가 오류가 났습니다. 잠시 뒤 다시 해 주세요."
