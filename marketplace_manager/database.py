"""Local SQLite persistence for Listora (SQLAlchemy 2.0).

Data lives in a per-user directory, never beside the executable:
``$LISTORA_DATA_DIR`` if set, else ``%LOCALAPPDATA%\\Listora`` on Windows,
else ``~/.listora``. The database file is ``listora.db`` inside it.

Tests may pass a temporary directory or an in-memory SQLite URL
(e.g. ``"sqlite:///:memory:"``) to :func:`get_engine`.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    create_engine,
    event,
    text,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

DATABASE_FILENAME = "listora.db"
DATA_DIR_ENV_VAR = "LISTORA_DATA_DIR"


def _now() -> datetime:
    """Naive UTC timestamp (SQLite stores naive datetimes)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def resolve_data_dir(data_dir: str | Path | None = None) -> Path:
    """Resolve (and create) the per-user data directory."""
    if data_dir is not None:
        path = Path(data_dir).expanduser()
    elif os.environ.get(DATA_DIR_ENV_VAR):
        path = Path(os.environ[DATA_DIR_ENV_VAR]).expanduser()
    elif sys.platform.startswith("win"):
        local_app_data = os.environ.get("LOCALAPPDATA")
        base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
        path = base / "Listora"
    else:
        path = Path.home() / ".listora"
    path.mkdir(parents=True, exist_ok=True)
    return path


def database_path(data_dir: str | Path | None = None) -> Path:
    return resolve_data_dir(data_dir) / DATABASE_FILENAME


def get_engine(data_dir: str | Path | None = None) -> Engine:
    """Create an engine for the local database.

    ``data_dir`` may be a directory path, or a SQLAlchemy URL string
    (anything containing ``"://"``), which is used as-is — this lets tests
    pass ``"sqlite:///:memory:"``.
    """
    if isinstance(data_dir, str) and "://" in data_dir:
        url = data_dir
    else:
        url = f"sqlite:///{database_path(data_dir)}"
    engine = create_engine(url, future=True)

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _record) -> None:  # noqa: ANN001
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


class Base(DeclarativeBase):
    pass


product_groups = Table(
    "product_groups",
    Base.metadata,
    Column("product_id", ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
    Column("group_id", ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True),
)

vehicle_groups = Table(
    "vehicle_groups",
    Base.metadata,
    Column("vehicle_id", ForeignKey("vehicles.id", ondelete="CASCADE"), primary_key=True),
    Column("group_id", ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True),
)


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    category: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    condition: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    brand: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    location: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    photos_folder: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    photos_names: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="draft", nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_renewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_now, onupdate=_now, nullable=False
    )

    groups: Mapped[list["Group"]] = relationship(
        secondary=product_groups, back_populates="products"
    )
    images: Mapped[list["Image"]] = relationship(back_populates="product")


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_type: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    make: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    model: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    mileage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fuel_type: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    location: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    photos_folder: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    photos_names: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="draft", nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_renewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_now, onupdate=_now, nullable=False
    )

    groups: Mapped[list["Group"]] = relationship(
        secondary=vehicle_groups, back_populates="vehicles"
    )
    images: Mapped[list["Image"]] = relationship(back_populates="vehicle")

    @property
    def display_title(self) -> str:
        parts = [str(self.year) if self.year else "", self.make, self.model]
        title = " ".join(part for part in parts if part).strip()
        return title or f"Vehicle #{self.id}"


class Template(Base):
    """Reusable title/description text with ``{placeholder}`` substitution."""

    __tablename__ = "templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300), unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(50), default="both", nullable=False)
    title_template: Mapped[str] = mapped_column(Text, default="", nullable=False)
    description_template: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_now, onupdate=_now, nullable=False
    )


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, nullable=False)

    products: Mapped[list[Product]] = relationship(
        secondary=product_groups, back_populates="groups"
    )
    vehicles: Mapped[list[Vehicle]] = relationship(
        secondary=vehicle_groups, back_populates="groups"
    )


class Image(Base):
    __tablename__ = "images"

    id: Mapped[int] = mapped_column(primary_key=True)
    file_path: Mapped[str] = mapped_column(String(2000), unique=True, nullable=False)
    file_name: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL"), nullable=True
    )
    vehicle_id: Mapped[int | None] = mapped_column(
        ForeignKey("vehicles.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, nullable=False)

    product: Mapped[Product | None] = relationship(back_populates="images")
    vehicle: Mapped[Vehicle | None] = relationship(back_populates="images")

    @property
    def exists(self) -> bool:
        """True if the referenced file is still present on disk."""
        return Path(self.file_path).is_file()


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_file: Mapped[str] = mapped_column(String(2000), default="", nullable=False)
    kind: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    rows_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rows_imported: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rows_skipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    errors: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, nullable=False)


class QueueJob(Base):
    """A manual publishing-checklist entry. The app never posts to Facebook."""

    __tablename__ = "queue_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL"), nullable=True
    )
    vehicle_id: Mapped[int | None] = mapped_column(
        ForeignKey("vehicles.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ActivityLog(Base):
    __tablename__ = "activity_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, nullable=False)


class AccountLabel(Base):
    """A user-chosen label for an account. Labels only — no credentials,
    cookies, or session data are ever stored."""

    __tablename__ = "account_labels"

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(300), unique=True, nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, nullable=False)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="", nullable=False)


# Columns added after the first release. ``create_all`` never alters an
# existing table, so pre-existing user databases need these added explicitly.
_ADDED_COLUMNS = {
    "products": ("published_at", "last_renewed_at"),
    "vehicles": ("published_at", "last_renewed_at"),
}


def _migrate_added_columns(engine: Engine) -> None:
    """Add post-release columns to existing tables (SQLite, idempotent)."""
    with engine.begin() as connection:
        for table, columns in _ADDED_COLUMNS.items():
            existing = {
                row[1]
                for row in connection.execute(text(f"PRAGMA table_info({table})"))
            }
            if not existing:
                continue  # table does not exist yet; create_all handles it
            for column in columns:
                if column not in existing:
                    connection.execute(
                        text(f"ALTER TABLE {table} ADD COLUMN {column} DATETIME")
                    )


def init_db(engine: Engine) -> None:
    """Create all tables if missing and migrate older databases in place."""
    Base.metadata.create_all(engine)
    _migrate_added_columns(engine)


def get_session_factory(engine: Engine) -> sessionmaker:
    """Session factory; ``expire_on_commit=False`` so the UI can read
    attributes after the handler's session has committed and closed."""
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


# Backwards-friendly alias.
make_session_factory = get_session_factory
