"""계정, 로그인, 사용 횟수, 상품 주인. data/app.db (SQLite) 한 파일에 저장."""
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sqlite3
import threading
import time
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from .config import DATA_DIR

DB_PATH = DATA_DIR / "app.db"
KINDS = {"analyze": "상품 분석", "plan": "문구 작성", "image": "AI 사진", "lora": "상품 학습"}
UNITS = {"analyze": "회", "plan": "회", "image": "장", "lora": "회"}
DEFAULT_LIMITS = {"analyze": 10, "plan": 10, "image": 40, "lora": 0}
SIGNUP_MODES = ("approve", "open", "closed")
SESSION_DAYS = 30
KST = timezone(timedelta(hours=9))
log = logging.getLogger("uvicorn.error")


class AccountError(ValueError):
    """화면에 그대로 보여줄 메시지."""


class LimitError(AccountError):
    pass


@contextmanager
def _db(write: bool = False):
    con = sqlite3.connect(DB_PATH, timeout=15, isolation_level=None)
    con.row_factory = sqlite3.Row
    try:
        con.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield con
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    finally:
        con.close()


def init() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL, pw TEXT NOT NULL,
            role TEXT NOT NULL, status TEXT NOT NULL, limits TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS usage(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, kind TEXT NOT NULL,
            n INTEGER NOT NULL, created REAL NOT NULL, running INTEGER NOT NULL DEFAULT 1);
        CREATE INDEX IF NOT EXISTS usage_user ON usage(user_id, created);
        CREATE TABLE IF NOT EXISTS owners(pid TEXT PRIMARY KEY, user_id INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS owners_user ON owners(user_id);
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT NOT NULL);
    """)
    con.execute("DELETE FROM usage WHERE running=1")  # 서버가 꺼져 끝내지 못한 작업은 횟수를 돌려준다
    con.commit()
    con.close()
    if needs_setup():
        log.warning("[PageCraft] 관리자 계정이 아직 없습니다. 설정 코드: %s", setup_code())


# ---------- 비밀번호 ----------

def _hash(pw: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    return salt.hex() + "$" + hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def _check(pw: str, stored: str) -> bool:
    return hmac.compare_digest(_hash(pw, bytes.fromhex(stored.split("$")[0])), stored)


_DUMMY = _hash("없는 계정도 같은 시간이 걸리게")


def _valid(email: str, pw: str) -> str:
    email = (email or "").strip().lower()
    if len(email) > 200 or not re.fullmatch(r"[^@\s<>\"']+@[^@\s<>\"']+\.[^@\s<>\"']+", email):
        raise AccountError("이메일 주소를 확인해 주세요.")
    _valid_pw(pw)
    return email


def _valid_pw(pw: str) -> None:
    if not 8 <= len(pw or "") <= 200:
        raise AccountError("비밀번호는 8자 이상이어야 합니다.")


# ---------- 시도 횟수 제한 (비밀번호 대입 막기) ----------

_tries: dict[str, list[float]] = defaultdict(list)
_tries_lock = threading.Lock()


def throttle(key: str, limit: int, seconds: int) -> None:
    now = time.time()
    with _tries_lock:
        if len(_tries) > 10000:
            for k in [k for k, v in _tries.items() if not v or v[-1] < now - 3600]:
                del _tries[k]
        _tries[key] = [t for t in _tries[key] if t > now - seconds]
        if len(_tries[key]) >= limit:
            raise LimitError("시도가 너무 많습니다. 잠시 뒤 다시 해 주세요.")
        _tries[key].append(now)


def forgive(key: str) -> None:
    with _tries_lock:
        _tries.pop(key, None)


# ---------- 설정 ----------

def get_settings() -> dict:
    with _db() as c:
        saved = {r["k"]: json.loads(r["v"]) for r in c.execute("SELECT k, v FROM settings")}
    return {"signup": saved.get("signup", "approve"), "limits": {**DEFAULT_LIMITS, **saved.get("limits", {})}}


def save_settings(signup: str, limits: dict) -> None:
    if signup not in SIGNUP_MODES:
        raise AccountError("가입 방식을 확인해 주세요.")
    with _db(True) as c:
        for k, v in (("signup", signup), ("limits", clean_limits(limits))):
            c.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, json.dumps(v)))


def clean_limits(limits: dict) -> dict:
    """None은 제한 없음."""
    out = {}
    for k, label in KINDS.items():
        v = (limits or {}).get(k)
        if v is not None and (isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 1_000_000):
            raise AccountError(f"{label} 횟수는 0 이상의 숫자로 적어 주세요.")
        out[k] = v
    return out


# ---------- 가입, 로그인 ----------

def needs_setup() -> bool:
    with _db() as c:
        return c.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None


_code = os.getenv("PAGECRAFT_SETUP_CODE") or f"{secrets.randbelow(10**8):08d}"


def setup_code() -> str:
    return _code


def _insert(c, email: str, pw_hash: str, role: str, status: str, limits: dict) -> int:
    try:
        return c.execute("INSERT INTO users(email,pw,role,status,limits,created) VALUES(?,?,?,?,?,?)",
                         (email, pw_hash, role, status, json.dumps(limits), time.time())).lastrowid
    except sqlite3.IntegrityError:
        raise AccountError("이미 가입한 이메일입니다.")


def create_admin(email: str, pw: str, code: str, legacy_pids: list[str]) -> int:
    """첫 관리자. 로그인 기능이 생기기 전에 만든 상품은 이 계정이 갖는다."""
    if not hmac.compare_digest((code or "").strip().encode(), _code.encode()):
        raise AccountError("설정 코드가 다릅니다. PageCraft 실행 창에 나온 코드를 넣어 주세요.")
    email, pw_hash = _valid(email, pw), _hash(pw)
    with _db(True) as c:
        if c.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            raise AccountError("관리자 계정이 이미 있습니다.")
        uid = _insert(c, email, pw_hash, "admin", "active", {k: None for k in KINDS})
        c.executemany("INSERT OR IGNORE INTO owners VALUES(?,?)", [(p, uid) for p in legacy_pids])
    return uid


def signup(email: str, pw: str) -> tuple[int, str]:
    s = get_settings()
    if s["signup"] == "closed" or needs_setup():
        raise AccountError("지금은 가입을 받지 않습니다.")
    email, pw_hash = _valid(email, pw), _hash(pw)
    status = "active" if s["signup"] == "open" else "pending"
    with _db(True) as c:
        return _insert(c, email, pw_hash, "user", status, s["limits"]), status


def login(email: str, pw: str) -> int:
    with _db() as c:
        u = c.execute("SELECT * FROM users WHERE email=?", ((email or "").strip().lower(),)).fetchone()
    ok = _check((pw or "")[:200], u["pw"] if u else _DUMMY)
    if not u or not ok:
        raise AccountError("이메일이나 비밀번호가 다릅니다.")
    if u["status"] == "pending":
        raise AccountError("관리자 승인을 기다리는 계정입니다.")
    if u["status"] != "active":
        raise AccountError("사용이 중지된 계정입니다. 관리자에게 문의해 주세요.")
    return u["id"]


def _token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def open_session(uid: int) -> str:
    raw = secrets.token_urlsafe(32)
    with _db(True) as c:
        c.execute("DELETE FROM sessions WHERE expires<?", (time.time(),))
        c.execute("INSERT INTO sessions VALUES(?,?,?)", (_token(raw), uid, time.time() + SESSION_DAYS * 86400))
    return raw


def close_session(raw: str) -> None:
    with _db(True) as c:
        c.execute("DELETE FROM sessions WHERE token=?", (_token(raw),))


def session_user(raw: str | None) -> dict | None:
    if not raw:
        return None
    with _db() as c:
        u = c.execute("SELECT u.id, u.email, u.role FROM sessions s JOIN users u ON u.id=s.user_id "
                      "WHERE s.token=? AND s.expires>? AND u.status='active'", (_token(raw), time.time())).fetchone()
    return dict(u) if u else None


def change_password(uid: int, old: str, new: str) -> None:
    _valid_pw(new)
    with _db() as c:
        stored = c.execute("SELECT pw FROM users WHERE id=?", (uid,)).fetchone()["pw"]
    if not _check((old or "")[:200], stored):
        raise AccountError("지금 비밀번호가 다릅니다.")
    _set_password(uid, new)


def _set_password(uid: int, new: str) -> None:
    """바꾸면 모든 기기에서 로그아웃된다."""
    pw_hash = _hash(new)
    with _db(True) as c:
        c.execute("UPDATE users SET pw=? WHERE id=?", (pw_hash, uid))
        c.execute("DELETE FROM sessions WHERE user_id=?", (uid,))


# ---------- 상품 주인 ----------

def own(pid: str, uid: int, max_products: int) -> None:
    with _db(True) as c:
        if c.execute("SELECT COUNT(*) FROM owners WHERE user_id=?", (uid,)).fetchone()[0] >= max_products:
            raise AccountError(f"상품은 {max_products}개까지 만들 수 있습니다.")
        c.execute("INSERT INTO owners VALUES(?,?)", (pid, uid))


def disown(pid: str) -> None:
    with _db(True) as c:
        c.execute("DELETE FROM owners WHERE pid=?", (pid,))


def owns(pid: str, uid: int) -> bool:
    with _db() as c:
        return c.execute("SELECT 1 FROM owners WHERE pid=? AND user_id=?", (pid, uid)).fetchone() is not None


def pids_of(uid: int) -> list[str]:
    with _db() as c:
        return [r["pid"] for r in c.execute("SELECT pid FROM owners WHERE user_id=?", (uid,))]


# ---------- 사용 횟수 (매달 1일 0시, 한국 시간에 다시 시작) ----------

def _month_start() -> float:
    return datetime.now(KST).replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()


def _used(c, uid: int) -> dict:
    rows = c.execute("SELECT kind, SUM(n) t FROM usage WHERE user_id=? AND created>=? GROUP BY kind", (uid, _month_start()))
    return {**{k: 0 for k in KINDS}, **{r["kind"]: r["t"] for r in rows}}


def usage(uid: int) -> dict:
    with _db() as c:
        limits = json.loads(c.execute("SELECT limits FROM users WHERE id=?", (uid,)).fetchone()["limits"])
        used = _used(c, uid)
    return {k: {"label": KINDS[k], "unit": UNITS[k], "used": used[k], "limit": limits.get(k)} for k in KINDS}


def reserve(uid: int, kind: str, n: int = 1) -> int:
    """작업을 시작하기 전에 횟수를 먼저 뺀다. 동시에 눌러도 제한을 넘지 않는다."""
    with _db(True) as c:
        limit = json.loads(c.execute("SELECT limits FROM users WHERE id=?", (uid,)).fetchone()["limits"]).get(kind)
        if limit is not None:
            left = max(0, limit - _used(c, uid)[kind])
            if n > left:
                need = f"{n}{UNITS[kind]}이 필요한데 " if n > 1 and left else ""
                raise LimitError(f"이번 달 {KINDS[kind]} 횟수가 부족합니다. {need}{left}{UNITS[kind]} 남았습니다.")
        return c.execute("INSERT INTO usage(user_id,kind,n,created) VALUES(?,?,?,?)", (uid, kind, n, time.time())).lastrowid


def settle(usage_id: int, used: int) -> None:
    """작업이 끝나면 실제로 쓴 만큼만 남긴다. 실패한 몫은 돌려준다."""
    with _db(True) as c:
        c.execute("UPDATE usage SET n=?, running=0 WHERE id=?", (used, usage_id))


# ---------- 관리자 ----------

def all_users() -> list[dict]:
    with _db() as c:
        out = []
        for u in c.execute("SELECT * FROM users ORDER BY status='pending' DESC, created DESC").fetchall():
            out.append({
                "id": u["id"], "email": u["email"], "role": u["role"], "status": u["status"], "created": u["created"],
                "limits": json.loads(u["limits"]), "used": _used(c, u["id"]),
                "products": c.execute("SELECT COUNT(*) FROM owners WHERE user_id=?", (u["id"],)).fetchone()[0],
            })
        return out


def update_user(uid: int, status: str | None, limits: dict | None) -> None:
    with _db(True) as c:
        u = c.execute("SELECT role FROM users WHERE id=?", (uid,)).fetchone()
        if not u:
            raise AccountError("사용자를 찾을 수 없습니다.")
        if status is not None:
            if status not in ("active", "blocked"):
                raise AccountError("상태를 확인해 주세요.")
            if u["role"] == "admin":
                raise AccountError("관리자 계정은 중지할 수 없습니다.")
            c.execute("UPDATE users SET status=? WHERE id=?", (status, uid))
            if status == "blocked":
                c.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        if limits is not None:
            c.execute("UPDATE users SET limits=? WHERE id=?", (json.dumps(clean_limits(limits)), uid))


def reset_password(uid: int) -> str:
    with _db() as c:
        if not c.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
            raise AccountError("사용자를 찾을 수 없습니다.")
    temp = secrets.token_urlsafe(9)
    _set_password(uid, temp)
    return temp


if __name__ == "__main__":  # 관리자가 비밀번호를 잊었을 때: python -m app.accounts 이메일
    import sys

    if len(sys.argv) != 2:
        sys.exit("python -m app.accounts EMAIL")
    with _db() as con:
        row = con.execute("SELECT id FROM users WHERE email=?", (sys.argv[1].strip().lower(),)).fetchone()
    print(reset_password(row["id"]) if row else "no such account")
