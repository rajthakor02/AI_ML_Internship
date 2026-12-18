"""Practical 12: Task Manager REST API using FastAPI, SQLAlchemy, Pydantic, and pytest."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import math
import os
import secrets
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Annotated, Generator, Optional

import jwt
import pytest
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, create_engine, event, func, or_, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, selectinload, sessionmaker

# ---------------------------------------------------------------------------
# 1. Configuration & Database Setup
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_URL = f"sqlite:///{(BASE_DIR / 'task_manager.db').as_posix()}"
DATABASE_URL = os.getenv("TASK_API_DATABASE_URL", DEFAULT_DB_URL)

SECRET_KEY = os.getenv("TASK_API_SECRET_KEY", "dev-practical-12-secret-key-change-in-prod")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60
PBKDF2_ITERATIONS = 100_000


def create_sqlite_engine(database_url: str):
    """Create a SQLAlchemy engine with SQLite foreign-key enforcement."""
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    eng = create_engine(database_url, connect_args=connect_args, future=True)

    if database_url.startswith("sqlite"):

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return eng


engine = create_sqlite_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Declarative base for SQLAlchemy ORM models."""


def utc_now() -> datetime:
    """Return current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# 2. Domain Enums & SQLAlchemy ORM Models
# ---------------------------------------------------------------------------


class TaskStatus(str, Enum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class TaskPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class SortField(str, Enum):
    ID = "id"
    CREATED_AT = "created_at"
    UPDATED_AT = "updated_at"
    DUE_DATE = "due_date"
    PRIORITY = "priority"


class SortOrder(str, Enum):
    ASC = "asc"
    DESC = "desc"


class User(Base):
    """Registered application user."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(120), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    tasks: Mapped[list["Task"]] = relationship(
        back_populates="owner",
        cascade="all, delete-orphan",
    )


class Task(Base):
    """Task owned by a single user."""

    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=TaskStatus.TODO.value, index=True, nullable=False)
    priority: Mapped[str] = mapped_column(String(20), default=TaskPriority.MEDIUM.value, index=True, nullable=False)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    owner: Mapped["User"] = relationship(back_populates="tasks")
    subtasks: Mapped[list["Subtask"]] = relationship(
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="Subtask.id",
    )


class Subtask(Base):
    """Checklist item belonging to a parent task."""

    __tablename__ = "subtasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    is_done: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    task: Mapped["Task"] = relationship(back_populates="subtasks")


# ---------------------------------------------------------------------------
# 3. Pydantic Schemas
# ---------------------------------------------------------------------------


def _strip_non_empty(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} cannot be blank.")
    return cleaned


class UserRegister(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: Optional[str] = Field(default=None, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        return _strip_non_empty(v, "Username")

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip().lower()
        if not cleaned:
            return None
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Invalid email address format.")
        return cleaned


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: Optional[str]
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class SubtaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    is_done: bool = False

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        return _strip_non_empty(v, "Subtask title")


class SubtaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    is_done: Optional[bool] = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _strip_non_empty(v, "Subtask title")


class SubtaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    title: str
    is_done: bool
    created_at: datetime
    updated_at: datetime


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    status: TaskStatus = TaskStatus.TODO
    priority: TaskPriority = TaskPriority.MEDIUM
    due_date: Optional[date] = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        return _strip_non_empty(v, "Task title")


class TaskPut(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    status: TaskStatus
    priority: TaskPriority
    due_date: Optional[date] = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        return _strip_non_empty(v, "Task title")


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    status: Optional[TaskStatus] = None
    priority: Optional[TaskPriority] = None
    due_date: Optional[date] = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _strip_non_empty(v, "Task title")


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int
    title: str
    description: str
    status: TaskStatus
    priority: TaskPriority
    due_date: Optional[date]
    created_at: datetime
    updated_at: datetime
    subtasks: list[SubtaskOut] = []


class PaginatedTasksOut(BaseModel):
    items: list[TaskOut]
    total: int
    page: int
    page_size: int
    total_pages: int


# ---------------------------------------------------------------------------
# 4. Password Hashing & JWT Helpers
# ---------------------------------------------------------------------------


def hash_password(password: str) -> str:
    """Hash a password with a per-user random salt using PBKDF2-HMAC-SHA256."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        scheme, iter_str, salt_hex, digest_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, TypeError):
        return False

    candidate = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(candidate, expected)


def create_access_token(
    user_id: int,
    username: str,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Generate a signed HS256 JWT for an authenticated user."""
    now = utc_now()
    expire = now + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    payload = {
        "sub": str(user_id),
        "username": username,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Decode and verify a JWT, raising jwt.InvalidTokenError on failure."""
    return jwt.decode(token, SECRET_KEY, algorithms=[JWT_ALGORITHM])


# ---------------------------------------------------------------------------
# 5. FastAPI Dependencies & Ownership / Business Logic Helpers
# ---------------------------------------------------------------------------

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def get_db() -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session per request and ensure closure."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: DbSession,
) -> User:
    """Authenticate the caller from a Bearer JWT and return their User record."""
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        sub = payload.get("sub")
        user_id = int(sub) if sub is not None else None
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise credentials_exc

    if user_id is None:
        raise credentials_exc

    user = db.get(User, user_id)
    if user is None:
        raise credentials_exc
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_owned_task_or_404(db: Session, task_id: int, owner_id: int) -> Task:
    """Fetch a task only if it belongs to owner_id; otherwise return 404."""
    stmt = (
        select(Task)
        .options(selectinload(Task.subtasks))
        .where(Task.id == task_id, Task.owner_id == owner_id)
    )
    task = db.scalar(stmt)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
    return task


def get_owned_subtask_or_404(db: Session, task_id: int, subtask_id: int, owner_id: int) -> tuple[Task, Subtask]:
    """Fetch a subtask after verifying ownership of its parent task; otherwise 404."""
    task = get_owned_task_or_404(db, task_id, owner_id)
    stmt = select(Subtask).where(Subtask.id == subtask_id, Subtask.task_id == task.id)
    subtask = db.scalar(stmt)
    if subtask is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subtask not found.")
    return task, subtask


def ensure_task_can_be_done(db: Session, task: Task) -> None:
    """Enforce rule: a task cannot be marked done while any subtask is pending."""
    pending_count = db.scalar(
        select(func.count(Subtask.id)).where(
            Subtask.task_id == task.id,
            Subtask.is_done.is_(False),
        )
    )
    if pending_count and pending_count > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot mark task as done while subtasks are pending.",
        )


# ---------------------------------------------------------------------------
# 6. FastAPI Application & Routes
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Create database tables on application startup when using the default engine."""
    if get_db not in _app.dependency_overrides:
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Practical 12: Task Manager REST API",
    description="JWT-authenticated Task & Subtask Manager with ownership enforcement.",
    version="1.0.0",
    lifespan=lifespan,
)

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])
tasks_router = APIRouter(prefix="/tasks", tags=["Tasks & Subtasks"])


@auth_router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register_user(payload: UserRegister, db: DbSession) -> User:
    """Register a new user account with a securely hashed password."""
    existing = db.scalar(select(User).where(User.username == payload.username))
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already registered.")

    if payload.email is not None:
        existing_email = db.scalar(select(User).where(User.email == payload.email))
        if existing_email is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered.")

    user = User(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@auth_router.post("/login", response_model=TokenOut)
def login_user(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DbSession,
) -> TokenOut:
    """Verify user credentials and issue a JWT bearer token."""
    username = form_data.username.strip()
    user = db.scalar(select(User).where(User.username == username))
    if user is None or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(user_id=user.id, username=user.username)
    return TokenOut(access_token=token)


@auth_router.get("/me", response_model=UserOut)
def read_current_user(current_user: CurrentUser) -> User:
    """Return the currently authenticated user's profile."""
    return current_user


@tasks_router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, current_user: CurrentUser, db: DbSession) -> Task:
    """Create a new task owned by the authenticated user."""
    task = Task(
        owner_id=current_user.id,
        title=payload.title,
        description=payload.description,
        status=payload.status.value,
        priority=payload.priority.value,
        due_date=payload.due_date,
    )
    db.add(task)
    db.commit()
    return get_owned_task_or_404(db, task.id, current_user.id)


@tasks_router.get("", response_model=PaginatedTasksOut)
def list_tasks(
    current_user: CurrentUser,
    db: DbSession,
    status_filter: Annotated[Optional[TaskStatus], Query(alias="status")] = None,
    priority: Optional[TaskPriority] = None,
    search: Optional[str] = Query(default=None, min_length=1, max_length=100),
    due_after: Optional[date] = None,
    due_before: Optional[date] = None,
    sort_by: SortField = SortField.CREATED_AT,
    sort_order: SortOrder = SortOrder.DESC,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
) -> PaginatedTasksOut:
    """List the authenticated user's tasks with filtering, sorting, and pagination."""
    conditions = [Task.owner_id == current_user.id]

    if status_filter is not None:
        conditions.append(Task.status == status_filter.value)
    if priority is not None:
        conditions.append(Task.priority == priority.value)
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(or_(Task.title.ilike(pattern), Task.description.ilike(pattern)))
    if due_after is not None:
        conditions.append(Task.due_date >= due_after)
    if due_before is not None:
        conditions.append(Task.due_date <= due_before)

    total = db.scalar(select(func.count(Task.id)).where(*conditions)) or 0
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    sort_column_map = {
        SortField.ID: Task.id,
        SortField.CREATED_AT: Task.created_at,
        SortField.UPDATED_AT: Task.updated_at,
        SortField.DUE_DATE: Task.due_date,
        SortField.PRIORITY: Task.priority,
    }
    sort_col = sort_column_map[sort_by]
    order_clauses = [
        sort_col.asc() if sort_order == SortOrder.ASC else sort_col.desc(),
        Task.id.asc() if sort_order == SortOrder.ASC else Task.id.desc(),
    ]

    offset = (page - 1) * page_size
    stmt = (
        select(Task)
        .options(selectinload(Task.subtasks))
        .where(*conditions)
        .order_by(*order_clauses)
        .offset(offset)
        .limit(page_size)
    )
    items = list(db.scalars(stmt).all())

    return PaginatedTasksOut(
        items=[TaskOut.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@tasks_router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: int, current_user: CurrentUser, db: DbSession) -> Task:
    """Retrieve a single task if owned by the authenticated user (404 otherwise)."""
    return get_owned_task_or_404(db, task_id, current_user.id)


@tasks_router.patch("/{task_id}", response_model=TaskOut)
def patch_task(task_id: int, payload: TaskUpdate, current_user: CurrentUser, db: DbSession) -> Task:
    """Partially update an owned task, enforcing the pending-subtasks rule."""
    task = get_owned_task_or_404(db, task_id, current_user.id)
    updates = payload.model_dump(exclude_unset=True)

    if updates.get("status") == TaskStatus.DONE:
        ensure_task_can_be_done(db, task)

    for field, value in updates.items():
        if isinstance(value, Enum):
            setattr(task, field, value.value)
        else:
            setattr(task, field, value)

    task.updated_at = utc_now()
    db.commit()
    return get_owned_task_or_404(db, task.id, current_user.id)


@tasks_router.put("/{task_id}", response_model=TaskOut)
def put_task(task_id: int, payload: TaskPut, current_user: CurrentUser, db: DbSession) -> Task:
    """Replace an owned task's fields, enforcing the pending-subtasks rule."""
    task = get_owned_task_or_404(db, task_id, current_user.id)

    if payload.status == TaskStatus.DONE:
        ensure_task_can_be_done(db, task)

    task.title = payload.title
    task.description = payload.description
    task.status = payload.status.value
    task.priority = payload.priority.value
    task.due_date = payload.due_date
    task.updated_at = utc_now()

    db.commit()
    return get_owned_task_or_404(db, task.id, current_user.id)


@tasks_router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, current_user: CurrentUser, db: DbSession) -> None:
    """Delete an owned task and its subtasks."""
    task = get_owned_task_or_404(db, task_id, current_user.id)
    db.delete(task)
    db.commit()


# --- Subtask Routes ---


@tasks_router.post("/{task_id}/subtasks", response_model=SubtaskOut, status_code=status.HTTP_201_CREATED)
def create_subtask(
    task_id: int,
    payload: SubtaskCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> Subtask:
    """Add a subtask to an owned task."""
    task = get_owned_task_or_404(db, task_id, current_user.id)
    subtask = Subtask(task_id=task.id, title=payload.title, is_done=payload.is_done)
    db.add(subtask)

    # Keep invariant intact: a task cannot remain 'done' when a pending subtask is added.
    if not payload.is_done and task.status == TaskStatus.DONE.value:
        task.status = TaskStatus.IN_PROGRESS.value
        task.updated_at = utc_now()

    db.commit()
    db.refresh(subtask)
    return subtask


@tasks_router.get("/{task_id}/subtasks", response_model=list[SubtaskOut])
def list_subtasks(task_id: int, current_user: CurrentUser, db: DbSession) -> list[Subtask]:
    """List all subtasks belonging to an owned task."""
    task = get_owned_task_or_404(db, task_id, current_user.id)
    return list(task.subtasks)


@tasks_router.get("/{task_id}/subtasks/{subtask_id}", response_model=SubtaskOut)
def get_subtask(task_id: int, subtask_id: int, current_user: CurrentUser, db: DbSession) -> Subtask:
    """Retrieve a single subtask belonging to an owned task."""
    _, subtask = get_owned_subtask_or_404(db, task_id, subtask_id, current_user.id)
    return subtask


@tasks_router.patch("/{task_id}/subtasks/{subtask_id}", response_model=SubtaskOut)
def patch_subtask(
    task_id: int,
    subtask_id: int,
    payload: SubtaskUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> Subtask:
    """Update a subtask on an owned task."""
    task, subtask = get_owned_subtask_or_404(db, task_id, subtask_id, current_user.id)
    updates = payload.model_dump(exclude_unset=True)

    for field, value in updates.items():
        setattr(subtask, field, value)

    if updates.get("is_done") is False and task.status == TaskStatus.DONE.value:
        task.status = TaskStatus.IN_PROGRESS.value
        task.updated_at = utc_now()

    subtask.updated_at = utc_now()
    db.commit()
    db.refresh(subtask)
    return subtask


@tasks_router.delete("/{task_id}/subtasks/{subtask_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_subtask(task_id: int, subtask_id: int, current_user: CurrentUser, db: DbSession) -> None:
    """Delete a subtask from an owned task."""
    _, subtask = get_owned_subtask_or_404(db, task_id, subtask_id, current_user.id)
    db.delete(subtask)
    db.commit()


app.include_router(auth_router)
app.include_router(tasks_router)


# ---------------------------------------------------------------------------
# 7. Automated API Tests (pytest + FastAPI TestClient)
# ---------------------------------------------------------------------------


@pytest.fixture()
def client(tmp_path: Path):
    """Provide an isolated TestClient backed by a fresh per-test SQLite database."""
    db_file = tmp_path / "test_tasks.db"
    test_engine = create_sqlite_engine(f"sqlite:///{db_file.as_posix()}")
    TestSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()


def _register_and_login(
    client: TestClient,
    username: str,
    password: str = "secret123",
    email: Optional[str] = None,
) -> dict[str, str]:
    reg_payload: dict[str, str] = {"username": username, "password": password}
    if email is not None:
        reg_payload["email"] = email

    reg_res = client.post("/auth/register", json=reg_payload)
    assert reg_res.status_code == 201, reg_res.text

    login_res = client.post("/auth/login", data={"username": username, "password": password})
    assert login_res.status_code == 200, login_res.text
    token = login_res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_register_login_and_jwt_validation(client: TestClient) -> None:
    reg = client.post(
        "/auth/register",
        json={"username": "alice", "email": "Alice@Example.com", "password": "strongpassword"},
    )
    assert reg.status_code == 201
    user_data = reg.json()
    assert user_data["username"] == "alice"
    assert user_data["email"] == "alice@example.com"
    assert "password" not in user_data
    assert "password_hash" not in user_data

    # Duplicate username -> 409
    dup = client.post("/auth/register", json={"username": "alice", "password": "strongpassword"})
    assert dup.status_code == 409

    # Wrong password -> 401
    bad_login = client.post("/auth/login", data={"username": "alice", "password": "wrong"})
    assert bad_login.status_code == 401

    # Valid login -> JWT accepted by /auth/me
    good_login = client.post("/auth/login", data={"username": "alice", "password": "strongpassword"})
    assert good_login.status_code == 200
    token = good_login.json()["access_token"]

    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["username"] == "alice"

    # Missing, tampered, or expired JWT -> 401
    assert client.get("/tasks").status_code == 401
    assert client.get("/tasks", headers={"Authorization": "Bearer invalid.token.here"}).status_code == 401

    expired_token = create_access_token(
        user_id=user_data["id"],
        username="alice",
        expires_delta=timedelta(minutes=-5),
    )
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {expired_token}"}).status_code == 401


def test_task_crud_and_validation(client: TestClient) -> None:
    headers = _register_and_login(client, "bob")

    # Validation rejects blank title
    bad = client.post("/tasks", json={"title": "   "}, headers=headers)
    assert bad.status_code == 422

    # Create
    created = client.post(
        "/tasks",
        json={
            "title": "Build API",
            "description": "Implement FastAPI endpoints",
            "priority": "high",
            "due_date": "2026-12-31",
        },
        headers=headers,
    )
    assert created.status_code == 201
    task = created.json()
    task_id = task["id"]
    assert task["status"] == "todo"
    assert task["priority"] == "high"

    # Read
    fetched = client.get(f"/tasks/{task_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "Build API"

    # Partial update (PATCH)
    patched = client.patch(f"/tasks/{task_id}", json={"status": "in_progress"}, headers=headers)
    assert patched.status_code == 200
    assert patched.json()["status"] == "in_progress"

    # Full replace (PUT)
    replaced = client.put(
        f"/tasks/{task_id}",
        json={
            "title": "Build & Ship API",
            "description": "Updated description",
            "status": "done",
            "priority": "medium",
            "due_date": None,
        },
        headers=headers,
    )
    assert replaced.status_code == 200
    assert replaced.json()["status"] == "done"
    assert replaced.json()["title"] == "Build & Ship API"

    # Delete -> 204, subsequent GET -> 404
    deleted = client.delete(f"/tasks/{task_id}", headers=headers)
    assert deleted.status_code == 204
    assert client.get(f"/tasks/{task_id}", headers=headers).status_code == 404


def test_ownership_isolation_returns_404_for_other_user(client: TestClient) -> None:
    headers_a = _register_and_login(client, "user_a")
    headers_b = _register_and_login(client, "user_b")

    res_a = client.post("/tasks", json={"title": "User A Secret Task"}, headers=headers_a)
    assert res_a.status_code == 201
    task_a_id = res_a.json()["id"]

    sub_a = client.post(
        f"/tasks/{task_a_id}/subtasks",
        json={"title": "User A Subtask"},
        headers=headers_a,
    )
    assert sub_a.status_code == 201
    sub_a_id = sub_a.json()["id"]

    # Required test case: User B requesting User A's task gets 404
    assert client.get(f"/tasks/{task_a_id}", headers=headers_b).status_code == 404
    assert client.patch(f"/tasks/{task_a_id}", json={"title": "Hacked"}, headers=headers_b).status_code == 404
    assert (
        client.put(
            f"/tasks/{task_a_id}",
            json={"title": "Hacked", "description": "", "status": "done", "priority": "low"},
            headers=headers_b,
        ).status_code
        == 404
    )
    assert client.delete(f"/tasks/{task_a_id}", headers=headers_b).status_code == 404

    # User B cannot access or mutate User A's subtasks either
    assert client.get(f"/tasks/{task_a_id}/subtasks", headers=headers_b).status_code == 404
    assert (
        client.post(f"/tasks/{task_a_id}/subtasks", json={"title": "Injected"}, headers=headers_b).status_code == 404
    )
    assert (
        client.patch(
            f"/tasks/{task_a_id}/subtasks/{sub_a_id}",
            json={"is_done": True},
            headers=headers_b,
        ).status_code
        == 404
    )
    assert client.delete(f"/tasks/{task_a_id}/subtasks/{sub_a_id}", headers=headers_b).status_code == 404

    # User B's task list does not expose User A's task
    list_b = client.get("/tasks", headers=headers_b)
    assert list_b.status_code == 200
    assert list_b.json()["total"] == 0
    assert list_b.json()["items"] == []


def test_cannot_mark_task_done_while_subtasks_pending(client: TestClient) -> None:
    headers = _register_and_login(client, "charlie")

    task_res = client.post("/tasks", json={"title": "Launch Product"}, headers=headers)
    assert task_res.status_code == 201
    task_id = task_res.json()["id"]

    sub1 = client.post(f"/tasks/{task_id}/subtasks", json={"title": "Write docs"}, headers=headers).json()
    sub2 = client.post(f"/tasks/{task_id}/subtasks", json={"title": "Run QA"}, headers=headers).json()

    # Complete only sub1; sub2 is still pending
    assert (
        client.patch(f"/tasks/{task_id}/subtasks/{sub1['id']}", json={"is_done": True}, headers=headers).status_code
        == 200
    )

    # Task cannot be marked done via PATCH or PUT while sub2 is pending
    blocked_patch = client.patch(f"/tasks/{task_id}", json={"status": "done"}, headers=headers)
    assert blocked_patch.status_code == 400
    assert "pending" in blocked_patch.json()["detail"].lower()

    blocked_put = client.put(
        f"/tasks/{task_id}",
        json={"title": "Launch Product", "description": "", "status": "done", "priority": "medium"},
        headers=headers,
    )
    assert blocked_put.status_code == 400

    # Task status remains unchanged
    assert client.get(f"/tasks/{task_id}", headers=headers).json()["status"] == "todo"

    # Complete sub2 -> now task can be marked done
    assert (
        client.patch(f"/tasks/{task_id}/subtasks/{sub2['id']}", json={"is_done": True}, headers=headers).status_code
        == 200
    )
    done_res = client.patch(f"/tasks/{task_id}", json={"status": "done"}, headers=headers)
    assert done_res.status_code == 200
    assert done_res.json()["status"] == "done"

    # Reopening a subtask or adding a pending subtask moves a done task back to in_progress
    reopen = client.patch(f"/tasks/{task_id}/subtasks/{sub2['id']}", json={"is_done": False}, headers=headers)
    assert reopen.status_code == 200
    assert client.get(f"/tasks/{task_id}", headers=headers).json()["status"] == "in_progress"

    # Deleting the only pending subtask allows marking done again
    assert client.delete(f"/tasks/{task_id}/subtasks/{sub2['id']}", headers=headers).status_code == 204
    assert client.patch(f"/tasks/{task_id}", json={"status": "done"}, headers=headers).status_code == 200


def test_filter_and_pagination(client: TestClient) -> None:
    headers = _register_and_login(client, "dana")
    other_headers = _register_and_login(client, "evan")

    # Seed another user's task to ensure filters/counts never leak across users
    client.post("/tasks", json={"title": "Deploy API", "priority": "high"}, headers=other_headers)

    samples = [
        {"title": "Design schema", "description": "SQLite tables", "status": "done", "priority": "high", "due_date": "2026-12-10"},
        {"title": "Implement auth", "description": "JWT tokens", "status": "in_progress", "priority": "high", "due_date": "2026-12-15"},
        {"title": "Write API tests", "description": "Use pytest TestClient", "status": "todo", "priority": "medium", "due_date": "2026-12-20"},
        {"title": "Add API pagination", "description": "Page and page_size", "status": "todo", "priority": "low", "due_date": "2026-12-25"},
        {"title": "Polish README", "description": "Examples for API", "status": "todo", "priority": "low", "due_date": "2026-12-30"},
    ]
    for item in samples:
        res = client.post("/tasks", json=item, headers=headers)
        assert res.status_code == 201

    # Filter by status
    todo_res = client.get("/tasks", params={"status": "todo"}, headers=headers)
    assert todo_res.status_code == 200
    assert todo_res.json()["total"] == 3

    # Filter by priority + search
    high_api = client.get("/tasks", params={"priority": "high", "search": "JWT"}, headers=headers)
    assert high_api.status_code == 200
    assert high_api.json()["total"] == 1
    assert high_api.json()["items"][0]["title"] == "Implement auth"

    # Filter by due_date range
    due_range = client.get(
        "/tasks",
        params={"due_after": "2026-12-12", "due_before": "2026-12-22"},
        headers=headers,
    )
    assert due_range.status_code == 200
    assert due_range.json()["total"] == 2

    # Pagination
    p1 = client.get("/tasks", params={"page": 1, "page_size": 2, "sort_by": "id", "sort_order": "asc"}, headers=headers)
    p2 = client.get("/tasks", params={"page": 2, "page_size": 2, "sort_by": "id", "sort_order": "asc"}, headers=headers)
    p3 = client.get("/tasks", params={"page": 3, "page_size": 2, "sort_by": "id", "sort_order": "asc"}, headers=headers)
    p4 = client.get("/tasks", params={"page": 4, "page_size": 2, "sort_by": "id", "sort_order": "asc"}, headers=headers)

    assert p1.status_code == 200 and p1.json()["total"] == 5 and p1.json()["total_pages"] == 3
    assert [t["title"] for t in p1.json()["items"]] == ["Design schema", "Implement auth"]
    assert [t["title"] for t in p2.json()["items"]] == ["Write API tests", "Add API pagination"]
    assert [t["title"] for t in p3.json()["items"]] == ["Polish README"]
    assert p4.json()["items"] == []


# ---------------------------------------------------------------------------
# 8. CLI Entrypoint (Test Runner, Demo, and Uvicorn Server)
# ---------------------------------------------------------------------------


def run_demo() -> None:
    """Run an isolated in-memory-like TestClient walkthrough demonstrating all rules."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "demo_tasks.db"
        demo_engine = create_sqlite_engine(f"sqlite:///{db_file.as_posix()}")
        DemoSessionLocal = sessionmaker(bind=demo_engine, autoflush=False, autocommit=False, expire_on_commit=False)
        Base.metadata.create_all(bind=demo_engine)

        def override_demo_db() -> Generator[Session, None, None]:
            db = DemoSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_demo_db
        try:
            with TestClient(app) as client:
                alice_headers = _register_and_login(client, "alice_demo", "password123")
                bob_headers = _register_and_login(client, "bob_demo", "password123")

                task = client.post(
                    "/tasks",
                    json={"title": "Prepare Release", "priority": "high"},
                    headers=alice_headers,
                ).json()
                sub = client.post(
                    f"/tasks/{task['id']}/subtasks",
                    json={"title": "Verify migrations"},
                    headers=alice_headers,
                ).json()

                b_attempt = client.get(f"/tasks/{task['id']}", headers=bob_headers)
                print(f"[Ownership] User B requesting User A's task -> HTTP {b_attempt.status_code}")

                blocked = client.patch(f"/tasks/{task['id']}", json={"status": "done"}, headers=alice_headers)
                print(f"[Subtask Rule] Marking done with pending subtask -> HTTP {blocked.status_code}: {blocked.json()['detail']}")

                client.patch(f"/tasks/{task['id']}/subtasks/{sub['id']}", json={"is_done": True}, headers=alice_headers)
                completed = client.patch(f"/tasks/{task['id']}", json={"status": "done"}, headers=alice_headers)
                print(f"[Completed] Marking done after subtask finished -> HTTP {completed.status_code}, status={completed.json()['status']}")
        finally:
            app.dependency_overrides.clear()
            demo_engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Practical 12: Task Manager REST API")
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

    # Default behavior when executed directly: run tests and demo
    exit_code = pytest.main([__file__, "-v"])
    if exit_code != 0:
        raise SystemExit(exit_code)
    print()
    run_demo()


if __name__ == "__main__":
    main()
