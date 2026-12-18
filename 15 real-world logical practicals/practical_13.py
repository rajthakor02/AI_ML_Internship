"""Practical 13: URL Shortener API using FastAPI, SQLAlchemy, secrets, and pytest."""

from __future__ import annotations

import argparse
import math
import os
import re
import secrets
import string
import tempfile
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Callable, Generator, Optional

import pytest
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from fastapi.testclient import TestClient
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import DateTime, Integer, String, Text, create_engine, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

# ---------------------------------------------------------------------------
# 1. Configuration & Database Setup
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_URL = f"sqlite:///{(BASE_DIR / 'url_shortener.db').as_posix()}"
DATABASE_URL = os.getenv("URL_SHORTENER_DATABASE_URL", DEFAULT_DB_URL)

CODE_ALPHABET = string.ascii_letters + string.digits
DEFAULT_CODE_LENGTH = 7
MAX_CODE_GENERATION_ATTEMPTS = 10
RATE_LIMIT_MAX_REQUESTS = 10
RATE_LIMIT_WINDOW_SECONDS = 60.0

CUSTOM_CODE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{3,32}$")
RESERVED_CODES = {"shorten", "stats", "health", "docs", "redoc", "openapi.json"}


def create_db_engine(database_url: str):
    """Create a SQLAlchemy engine configured for SQLite or other backends."""
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args, future=True)


engine = create_db_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Declarative base for SQLAlchemy ORM models."""


def utc_now() -> datetime:
    """Return current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g., returned by SQLite) to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


# ---------------------------------------------------------------------------
# 2. SQLAlchemy ORM Model
# ---------------------------------------------------------------------------


class ShortURL(Base):
    """Stored short code mapped to its original URL, expiry, and click count."""

    __tablename__ = "short_urls"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    original_url: Mapped[str] = mapped_column(Text, nullable=False)
    clicks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_accessed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


# ---------------------------------------------------------------------------
# 3. Pydantic Schemas
# ---------------------------------------------------------------------------


class ShortenRequest(BaseModel):
    url: AnyHttpUrl
    expires_in_seconds: Optional[int] = Field(default=None, gt=0, le=31_536_000)
    expires_at: Optional[datetime] = None
    custom_code: Optional[str] = Field(default=None, min_length=3, max_length=32)

    @field_validator("custom_code")
    @classmethod
    def validate_custom_code(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not CUSTOM_CODE_PATTERN.fullmatch(cleaned):
            raise ValueError("custom_code must be 3-32 characters using letters, digits, '-' or '_'.")
        if cleaned.lower() in RESERVED_CODES:
            raise ValueError(f"'{cleaned}' is a reserved path and cannot be used as a short code.")
        return cleaned

    @model_validator(mode="after")
    def validate_expiry_fields(self) -> "ShortenRequest":
        if self.expires_in_seconds is not None and self.expires_at is not None:
            raise ValueError("Provide either 'expires_in_seconds' or 'expires_at', not both.")
        return self


class ShortURLOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    short_url: str
    original_url: str
    clicks: int
    created_at: datetime
    expires_at: Optional[datetime]
    is_expired: bool


class ShortURLStatsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    original_url: str
    clicks: int
    created_at: datetime
    expires_at: Optional[datetime]
    last_accessed_at: Optional[datetime]
    is_expired: bool


# ---------------------------------------------------------------------------
# 4. Code Generation & In-Memory Rate Limiter
# ---------------------------------------------------------------------------


def generate_short_code(length: int = DEFAULT_CODE_LENGTH) -> str:
    """Generate a cryptographically random URL-safe code using the secrets module."""
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(length))


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-client sliding-window rate limiter."""

    def __init__(
        self,
        max_requests: int = RATE_LIMIT_MAX_REQUESTS,
        window_seconds: float = RATE_LIMIT_WINDOW_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.clock = clock
        self._requests: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, client_key: str) -> tuple[bool, int]:
        """Record a request if under the limit; otherwise return (False, retry_after_seconds)."""
        now = self.clock()
        cutoff = now - self.window_seconds

        with self._lock:
            bucket = self._requests.setdefault(client_key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self.max_requests:
                retry_after = max(1, math.ceil(bucket[0] + self.window_seconds - now))
                return False, retry_after

            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        """Clear all tracked client request timestamps."""
        with self._lock:
            self._requests.clear()


rate_limiter = SlidingWindowRateLimiter()


def get_client_identifier(request: Request) -> str:
    """Determine client IP/identifier for per-client rate limiting."""
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        first_ip = forwarded_for.split(",", 1)[0].strip()
        if first_ip:
            return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


# ---------------------------------------------------------------------------
# 5. FastAPI Dependencies & Helpers
# ---------------------------------------------------------------------------


def get_db() -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session per request and ensure closure."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_now() -> datetime:
    """Dependency providing current UTC time (overridable in tests)."""
    return utc_now()


def get_rate_limiter() -> SlidingWindowRateLimiter:
    """Dependency providing the active rate limiter (overridable in tests)."""
    return rate_limiter


def enforce_create_rate_limit(
    request: Request,
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_rate_limiter)],
) -> None:
    """Reject requests exceeding 10 link creations per minute per client with HTTP 429."""
    client_key = get_client_identifier(request)
    allowed, retry_after = limiter.allow(client_key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: maximum {limiter.max_requests} links per minute.",
            headers={"Retry-After": str(retry_after)},
        )


DbSession = Annotated[Session, Depends(get_db)]
CurrentTime = Annotated[datetime, Depends(get_now)]


def is_link_expired(link: ShortURL, now: datetime) -> bool:
    """Return True if the link has an expiration timestamp in the past or equal to now."""
    if link.expires_at is None:
        return False
    return ensure_utc(now) >= ensure_utc(link.expires_at)


def create_unique_short_url(
    db: Session,
    original_url: str,
    now: datetime,
    expires_at: Optional[datetime] = None,
    custom_code: Optional[str] = None,
) -> ShortURL:
    """Persist a ShortURL row, guaranteeing code uniqueness."""
    if custom_code is not None:
        existing = db.scalar(select(ShortURL).where(ShortURL.code == custom_code))
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Short code '{custom_code}' is already in use.",
            )
        link = ShortURL(
            code=custom_code,
            original_url=original_url,
            created_at=now,
            expires_at=expires_at,
        )
        db.add(link)
        db.commit()
        db.refresh(link)
        return link

    for _ in range(MAX_CODE_GENERATION_ATTEMPTS):
        candidate = generate_short_code()
        if candidate.lower() in RESERVED_CODES:
            continue
        if db.scalar(select(ShortURL.id).where(ShortURL.code == candidate)) is not None:
            continue

        link = ShortURL(
            code=candidate,
            original_url=original_url,
            created_at=now,
            expires_at=expires_at,
        )
        db.add(link)
        try:
            db.commit()
            db.refresh(link)
            return link
        except IntegrityError:
            db.rollback()

    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Could not generate a unique short code. Please try again.",
    )


# ---------------------------------------------------------------------------
# 6. FastAPI Application & Routes
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Create database tables on startup when using the default engine."""
    if get_db not in _app.dependency_overrides:
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Practical 13: URL Shortener API",
    description="Shortens URLs with unique secrets-generated codes, expiry (410), stats, and rate limiting (429).",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Basic health endpoint."""
    return {"status": "ok"}


@app.post(
    "/shorten",
    response_model=ShortURLOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_create_rate_limit)],
    tags=["URL Shortener"],
)
def create_short_link(
    payload: ShortenRequest,
    request: Request,
    db: DbSession,
    now: CurrentTime,
) -> ShortURLOut:
    """Create a new short link (rate limited to 10 creations per minute per client)."""
    expires_at: Optional[datetime] = None
    if payload.expires_in_seconds is not None:
        expires_at = ensure_utc(now) + timedelta(seconds=payload.expires_in_seconds)
    elif payload.expires_at is not None:
        expires_at = ensure_utc(payload.expires_at)
        if expires_at <= ensure_utc(now):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="expires_at must be in the future.",
            )

    link = create_unique_short_url(
        db=db,
        original_url=str(payload.url),
        now=ensure_utc(now),
        expires_at=expires_at,
        custom_code=payload.custom_code,
    )
    short_url = str(request.url_for("redirect_to_original", code=link.code))
    return ShortURLOut(
        code=link.code,
        short_url=short_url,
        original_url=link.original_url,
        clicks=link.clicks,
        created_at=ensure_utc(link.created_at),
        expires_at=ensure_utc(link.expires_at) if link.expires_at else None,
        is_expired=is_link_expired(link, now),
    )


@app.get("/stats/{code}", response_model=ShortURLStatsOut, tags=["URL Shortener"])
def get_link_stats(code: str, db: DbSession, now: CurrentTime) -> ShortURLStatsOut:
    """Return click statistics and metadata for a short code."""
    link = db.scalar(select(ShortURL).where(ShortURL.code == code))
    if link is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Short link not found.")

    return ShortURLStatsOut(
        code=link.code,
        original_url=link.original_url,
        clicks=link.clicks,
        created_at=ensure_utc(link.created_at),
        expires_at=ensure_utc(link.expires_at) if link.expires_at else None,
        last_accessed_at=ensure_utc(link.last_accessed_at) if link.last_accessed_at else None,
        is_expired=is_link_expired(link, now),
    )


@app.get("/{code}", name="redirect_to_original", tags=["URL Shortener"])
def redirect_to_original(code: str, db: DbSession, now: CurrentTime) -> RedirectResponse:
    """Increment click counter and redirect to the original URL; return 410 if expired."""
    link = db.scalar(select(ShortURL).where(ShortURL.code == code))
    if link is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Short link not found.")

    current_time = ensure_utc(now)
    if is_link_expired(link, current_time):
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Short link has expired.")

    db.execute(
        update(ShortURL)
        .where(ShortURL.id == link.id)
        .values(clicks=ShortURL.clicks + 1, last_accessed_at=current_time)
    )
    db.commit()

    return RedirectResponse(
        url=link.original_url,
        status_code=status.HTTP_307_TEMPORARY_REDIRECT,
        headers={"Cache-Control": "no-store"},
    )


# ---------------------------------------------------------------------------
# 7. Automated Tests (pytest + FastAPI TestClient)
# ---------------------------------------------------------------------------


class _FakeClock:
    """Controllable clock for deterministic rate-limit and expiry testing."""

    def __init__(self, start_monotonic: float = 1000.0, start_utc: Optional[datetime] = None) -> None:
        self.monotonic_value = start_monotonic
        self.utc_value = start_utc or datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)

    def monotonic(self) -> float:
        return self.monotonic_value

    def now_utc(self) -> datetime:
        return self.utc_value

    def advance(self, seconds: float) -> None:
        self.monotonic_value += seconds
        self.utc_value += timedelta(seconds=seconds)


@pytest.fixture()
def api_env(tmp_path: Path):
    """Provide an isolated TestClient and controllable clock backed by a temp SQLite DB."""
    db_file = tmp_path / "test_urls.db"
    test_engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    TestSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=test_engine)

    clock = _FakeClock()
    test_limiter = SlidingWindowRateLimiter(
        max_requests=RATE_LIMIT_MAX_REQUESTS,
        window_seconds=RATE_LIMIT_WINDOW_SECONDS,
        clock=clock.monotonic,
    )

    def override_get_db() -> Generator[Session, None, None]:
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_now] = clock.now_utc
    app.dependency_overrides[get_rate_limiter] = lambda: test_limiter

    try:
        with TestClient(app) as client:
            yield client, clock
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()


def test_create_short_link_unique_codes_and_validation(api_env) -> None:
    client, _clock = api_env

    # Invalid URL -> 422
    bad_url = client.post("/shorten", json={"url": "not-a-valid-url"})
    assert bad_url.status_code == 422

    # Create two short links for the same URL -> distinct unique codes
    r1 = client.post("/shorten", json={"url": "https://example.com/articles/1"})
    r2 = client.post("/shorten", json={"url": "https://example.com/articles/1"})
    assert r1.status_code == 201
    assert r2.status_code == 201

    d1, d2 = r1.json(), r2.json()
    assert d1["code"] != d2["code"]
    assert d1["clicks"] == 0
    assert d1["is_expired"] is False
    assert d1["short_url"].endswith(f"/{d1['code']}")

    # Custom code creation and uniqueness conflict -> 409
    custom = client.post(
        "/shorten",
        json={"url": "https://fastapi.tiangolo.com/", "custom_code": "fastapi-docs"},
    )
    assert custom.status_code == 201
    assert custom.json()["code"] == "fastapi-docs"

    dup = client.post(
        "/shorten",
        json={"url": "https://example.org/", "custom_code": "fastapi-docs"},
    )
    assert dup.status_code == 409


def test_redirect_and_click_statistics(api_env) -> None:
    client, _clock = api_env

    created = client.post("/shorten", json={"url": "https://www.python.org/downloads/"}).json()
    code = created["code"]

    # Unknown code -> 404
    assert client.get("/does-not-exist", follow_redirects=False).status_code == 404
    assert client.get("/stats/does-not-exist").status_code == 404

    # Visit 3 times without following external redirect
    for _ in range(3):
        redir = client.get(f"/{code}", follow_redirects=False)
        assert redir.status_code == status.HTTP_307_TEMPORARY_REDIRECT
        assert redir.headers["location"] == "https://www.python.org/downloads/"

    stats = client.get(f"/stats/{code}")
    assert stats.status_code == 200
    body = stats.json()
    assert body["clicks"] == 3
    assert body["original_url"] == "https://www.python.org/downloads/"
    assert body["last_accessed_at"] is not None
    assert body["is_expired"] is False


def test_expired_link_returns_410_and_stops_counting(api_env) -> None:
    client, clock = api_env

    created = client.post(
        "/shorten",
        json={"url": "https://example.com/temp-offer", "expires_in_seconds": 60},
    )
    assert created.status_code == 201
    code = created.json()["code"]

    # Before expiry: redirect succeeds and increments clicks to 1
    clock.advance(30)
    ok_redir = client.get(f"/{code}", follow_redirects=False)
    assert ok_redir.status_code == status.HTTP_307_TEMPORARY_REDIRECT

    # Past expiry: returns 410 Gone and does not increment clicks
    clock.advance(31)
    expired_redir = client.get(f"/{code}", follow_redirects=False)
    assert expired_redir.status_code == status.HTTP_410_GONE

    stats = client.get(f"/stats/{code}")
    assert stats.status_code == 200
    assert stats.json()["is_expired"] is True
    assert stats.json()["clicks"] == 1


def test_rate_limit_11th_create_request_returns_429(api_env) -> None:
    client, clock = api_env
    client_headers = {"X-Forwarded-For": "203.0.113.10"}

    # First 10 create requests within 1 minute succeed with 201
    for i in range(10):
        res = client.post(
            "/shorten",
            json={"url": f"https://example.com/item/{i}"},
            headers=client_headers,
        )
        assert res.status_code == 201, f"Request {i + 1} failed: {res.text}"

    # Required test case: 11th create request in a minute returns 429
    eleventh = client.post(
        "/shorten",
        json={"url": "https://example.com/item/11"},
        headers=client_headers,
    )
    assert eleventh.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert "Retry-After" in eleventh.headers

    # A different client is not blocked by the first client's quota
    other_client = client.post(
        "/shorten",
        json={"url": "https://example.com/other"},
        headers={"X-Forwarded-For": "203.0.113.99"},
    )
    assert other_client.status_code == 201

    # Once the 60-second window elapses, the first client can create links again
    clock.advance(61)
    recovered = client.post(
        "/shorten",
        json={"url": "https://example.com/item/recovered"},
        headers=client_headers,
    )
    assert recovered.status_code == 201


# ---------------------------------------------------------------------------
# 8. CLI Entrypoint (Test Runner, Demo, and Uvicorn Server)
# ---------------------------------------------------------------------------


def run_demo() -> None:
    """Run an isolated TestClient walkthrough showing shorten, redirect, expiry (410), and 429."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "demo_urls.db"
        demo_engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
        DemoSessionLocal = sessionmaker(bind=demo_engine, autoflush=False, autocommit=False, expire_on_commit=False)
        Base.metadata.create_all(bind=demo_engine)

        clock = _FakeClock()
        demo_limiter = SlidingWindowRateLimiter(
            max_requests=RATE_LIMIT_MAX_REQUESTS,
            window_seconds=RATE_LIMIT_WINDOW_SECONDS,
            clock=clock.monotonic,
        )

        def override_demo_db() -> Generator[Session, None, None]:
            db = DemoSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_demo_db
        app.dependency_overrides[get_now] = clock.now_utc
        app.dependency_overrides[get_rate_limiter] = lambda: demo_limiter

        try:
            with TestClient(app) as client:
                created = client.post(
                    "/shorten",
                    json={"url": "https://fastapi.tiangolo.com/", "expires_in_seconds": 60},
                ).json()
                code = created["code"]
                print(f"[Create] Short code '{code}' -> {created['original_url']}")

                redir = client.get(f"/{code}", follow_redirects=False)
                print(f"[Redirect] GET /{code} -> HTTP {redir.status_code} Location={redir.headers['location']}")

                stats = client.get(f"/stats/{code}").json()
                print(f"[Stats] clicks={stats['clicks']}, is_expired={stats['is_expired']}")

                clock.advance(61)
                expired = client.get(f"/{code}", follow_redirects=False)
                print(f"[Expiry] GET /{code} after expiry -> HTTP {expired.status_code}: {expired.json()['detail']}")

                clock.advance(61)
                for idx in range(1, 12):
                    res = client.post("/shorten", json={"url": f"https://example.com/{idx}"})
                    if res.status_code == 429:
                        print(f"[Rate Limit] Request #{idx} within 1 minute -> HTTP {res.status_code}: {res.json()['detail']}")
        finally:
            app.dependency_overrides.clear()
            demo_engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Practical 13: URL Shortener API")
    parser.add_argument("--test", action="store_true", help="Run automated pytest suite and exit")
    parser.add_argument("--demo", action="store_true", help="Run isolated API demo and exit")
    parser.add_argument("--serve", action="store_true", help="Run FastAPI server with uvicorn")
    parser.add_argument("--host", default="127.0.0.1", help="Host for uvicorn server (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port for uvicorn server (default: 8000)")
    args = parser.parse_args()

    if args.test:
        raise SystemExit(pytest.main([__file__, "-v"]))

    if args.demo:
        run_demo()
        return

    if args.serve:
        import uvicorn

        uvicorn.run(app, host=args.host, port=args.port)
        return

    exit_code = pytest.main([__file__, "-v"])
    if exit_code != 0:
        raise SystemExit(exit_code)
    print()
    run_demo()


if __name__ == "__main__":
    main()
