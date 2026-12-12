"""Application services for Listora.

Plain functions taking a SQLAlchemy session. They validate input and raise
``ValueError`` with a user-readable message on failure. Services flush but do
not commit — the caller (UI handler or test) owns the transaction.

The publishing queue is a manual checklist only: nothing here posts to
Facebook or automates a browser. Account entries are labels only.
"""

from __future__ import annotations

import csv
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .database import (
    AccountLabel,
    ActivityLog,
    Group,
    Image,
    ImportBatch,
    Product,
    QueueJob,
    Setting,
    Template,
    Vehicle,
    _now,
)

STATUSES = ("draft", "ready", "published", "archived")
TEMPLATE_KINDS = ("items", "vehicles", "both")
DEFAULT_RENEWAL_DAYS = 7
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}

ITEM_HEADERS = (
    "Title",
    "Photos Folder",
    "Photos Names",
    "Price",
    "Category",
    "Condition",
    "Brand",
    "Description",
    "Location",
    "Groups",
)
VEHICLE_HEADERS = (
    "Photos Folder",
    "Photos Names",
    "Vehicle Type",
    "Year",
    "Make",
    "Model",
    "Mileage",
    "Fuel Type",
    "Price",
    "Description",
    "Location",
    "Groups",
)


# --------------------------------------------------------------------------
# Validation helpers
# --------------------------------------------------------------------------

def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _parse_price(value: Any, *, required: bool = False) -> float | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ValueError("Price is required and must be a number.")
        return None
    if isinstance(value, bool):
        raise ValueError("Price must be a number.")
    if isinstance(value, (int, float)):
        price = float(value)
    else:
        cleaned = str(value).strip().replace(",", "")
        try:
            price = float(cleaned)
        except ValueError:
            raise ValueError(f"Price must be a number (got {value!r}).") from None
    if price < 0:
        raise ValueError("Price cannot be negative.")
    return price


def _parse_int(value: Any, label: str, *, required: bool = False) -> int | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ValueError(f"{label} is required and must be a whole number.")
        return None
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a whole number.")
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError(f"{label} must be a whole number.")
        return int(value)
    cleaned = str(value).strip().replace(",", "")
    try:
        return int(cleaned)
    except ValueError:
        raise ValueError(f"{label} must be a whole number (got {value!r}).") from None


def _validate_status(value: Any) -> str:
    status = _text(value).lower() or "draft"
    if status not in STATUSES:
        raise ValueError(
            f"Status must be one of: {', '.join(STATUSES)} (got {value!r})."
        )
    return status


def _split_names(value: Any) -> list[str]:
    """Split a semicolon-separated cell/entry into clean, de-duplicated names."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        raw: Iterable[Any] = value
    else:
        raw = str(value).split(";")
    names: list[str] = []
    seen: set[str] = set()
    for item in raw:
        name = _text(item)
        if name and name.lower() not in seen:
            seen.add(name.lower())
            names.append(name)
    return names


def _search_filter(columns, search: str | None):
    if not search or not search.strip():
        return None
    needle = f"%{search.strip().lower()}%"
    return or_(*(func.lower(func.coalesce(column, "")).like(needle) for column in columns))


# --------------------------------------------------------------------------
# Activity
# --------------------------------------------------------------------------

def log_activity(session: Session, action: str, detail: str = "") -> ActivityLog:
    entry = ActivityLog(action=_text(action), detail=_text(detail))
    session.add(entry)
    session.flush()
    return entry


def list_activity(session: Session, limit: int = 50) -> list[ActivityLog]:
    statement = (
        select(ActivityLog)
        .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
        .limit(limit)
    )
    return list(session.scalars(statement))


# --------------------------------------------------------------------------
# Groups
# --------------------------------------------------------------------------

def get_or_create_group(session: Session, name: str) -> Group:
    cleaned = _text(name)
    if not cleaned:
        raise ValueError("Group name is required.")
    group = session.scalar(
        select(Group).where(func.lower(Group.name) == cleaned.lower())
    )
    if group is None:
        group = Group(name=cleaned)
        session.add(group)
        session.flush()
    return group


def _resolve_groups(session: Session, group_names) -> list[Group]:
    return [get_or_create_group(session, name) for name in _split_names(group_names)]


def list_groups(session: Session) -> list[Group]:
    """All groups, each with ``product_count`` / ``vehicle_count`` attributes."""
    groups = list(session.scalars(select(Group).order_by(func.lower(Group.name))))
    for group in groups:
        group.product_count = len(group.products)  # type: ignore[attr-defined]
        group.vehicle_count = len(group.vehicles)  # type: ignore[attr-defined]
    return groups


def create_group(session: Session, name: str) -> Group:
    cleaned = _text(name)
    if not cleaned:
        raise ValueError("Group name is required.")
    existing = session.scalar(
        select(Group).where(func.lower(Group.name) == cleaned.lower())
    )
    if existing is not None:
        raise ValueError(f"A group named {existing.name!r} already exists.")
    group = Group(name=cleaned)
    session.add(group)
    session.flush()
    log_activity(session, "group_created", f"Group '{group.name}' created.")
    return group


def delete_group(session: Session, group_id: int) -> None:
    group = session.get(Group, group_id)
    if group is None:
        raise ValueError(f"Group {group_id} does not exist.")
    name = group.name
    session.delete(group)
    session.flush()
    log_activity(session, "group_deleted", f"Group '{name}' deleted.")


# --------------------------------------------------------------------------
# Products
# --------------------------------------------------------------------------

_PRODUCT_TEXT_FIELDS = (
    "category",
    "condition",
    "brand",
    "description",
    "location",
    "photos_folder",
    "photos_names",
)


def _apply_product_data(product: Product, data: dict, *, partial: bool) -> None:
    if not partial or "title" in data:
        title = _text(data.get("title"))
        if not title:
            raise ValueError("Product title is required.")
        product.title = title
    if not partial or "price" in data:
        product.price = _parse_price(data.get("price"))
    if not partial or "status" in data:
        product.status = _validate_status(data.get("status"))
    for field in _PRODUCT_TEXT_FIELDS:
        if not partial or field in data:
            setattr(product, field, _text(data.get(field)))


def create_product(
    session: Session, data: dict, group_names: list[str] | str | None = None
) -> Product:
    product = Product()
    _apply_product_data(product, data or {}, partial=False)
    if group_names is None and data and "groups" in data:
        group_names = data["groups"]
    product.groups = _resolve_groups(session, group_names)
    session.add(product)
    session.flush()
    log_activity(session, "product_created", f"Product '{product.title}' created.")
    return product


def get_product(session: Session, product_id: int) -> Product | None:
    return session.get(Product, product_id)


def update_product(
    session: Session,
    product_id: int,
    data: dict,
    group_names: list[str] | str | None = None,
) -> Product:
    product = session.get(Product, product_id)
    if product is None:
        raise ValueError(f"Product {product_id} does not exist.")
    _apply_product_data(product, data or {}, partial=True)
    if group_names is None and data and "groups" in data:
        group_names = data["groups"]
    if group_names is not None:
        product.groups = _resolve_groups(session, group_names)
    session.flush()
    log_activity(session, "product_updated", f"Product '{product.title}' updated.")
    return product


def delete_product(session: Session, product_id: int) -> None:
    product = session.get(Product, product_id)
    if product is None:
        raise ValueError(f"Product {product_id} does not exist.")
    title = product.title
    session.delete(product)
    session.flush()
    log_activity(session, "product_deleted", f"Product '{title}' deleted.")


def list_products(
    session: Session, search: str | None = None, status: str | None = None
) -> list[Product]:
    statement = select(Product)
    condition = _search_filter(
        (Product.title, Product.brand, Product.category, Product.description), search
    )
    if condition is not None:
        statement = statement.where(condition)
    if status and status.lower() != "all":
        statement = statement.where(Product.status == _validate_status(status))
    statement = statement.order_by(func.lower(Product.title), Product.id)
    return list(session.scalars(statement))


# --------------------------------------------------------------------------
# Vehicles
# --------------------------------------------------------------------------

_VEHICLE_TEXT_FIELDS = (
    "vehicle_type",
    "make",
    "model",
    "fuel_type",
    "description",
    "location",
    "photos_folder",
    "photos_names",
)


def _apply_vehicle_data(vehicle: Vehicle, data: dict, *, partial: bool) -> None:
    if not partial or "price" in data:
        vehicle.price = _parse_price(data.get("price"))
    if not partial or "status" in data:
        vehicle.status = _validate_status(data.get("status"))
    if not partial or "year" in data:
        year = _parse_int(data.get("year"), "Year")
        if year is not None and not 1900 <= year <= 2100:
            raise ValueError("Year must be between 1900 and 2100.")
        vehicle.year = year
    if not partial or "mileage" in data:
        mileage = _parse_int(data.get("mileage"), "Mileage")
        if mileage is not None and mileage < 0:
            raise ValueError("Mileage cannot be negative.")
        vehicle.mileage = mileage
    for field in _VEHICLE_TEXT_FIELDS:
        if not partial or field in data:
            setattr(vehicle, field, _text(data.get(field)))
    if not partial and not vehicle.make and not vehicle.model:
        raise ValueError("Vehicle make or model is required.")


def create_vehicle(
    session: Session, data: dict, group_names: list[str] | str | None = None
) -> Vehicle:
    vehicle = Vehicle()
    _apply_vehicle_data(vehicle, data or {}, partial=False)
    if group_names is None and data and "groups" in data:
        group_names = data["groups"]
    vehicle.groups = _resolve_groups(session, group_names)
    session.add(vehicle)
    session.flush()
    log_activity(session, "vehicle_created", f"Vehicle '{vehicle.display_title}' created.")
    return vehicle


def get_vehicle(session: Session, vehicle_id: int) -> Vehicle | None:
    return session.get(Vehicle, vehicle_id)


def update_vehicle(
    session: Session,
    vehicle_id: int,
    data: dict,
    group_names: list[str] | str | None = None,
) -> Vehicle:
    vehicle = session.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise ValueError(f"Vehicle {vehicle_id} does not exist.")
    _apply_vehicle_data(vehicle, data or {}, partial=True)
    if not vehicle.make and not vehicle.model:
        raise ValueError("Vehicle make or model is required.")
    if group_names is None and data and "groups" in data:
        group_names = data["groups"]
    if group_names is not None:
        vehicle.groups = _resolve_groups(session, group_names)
    session.flush()
    log_activity(session, "vehicle_updated", f"Vehicle '{vehicle.display_title}' updated.")
    return vehicle


def delete_vehicle(session: Session, vehicle_id: int) -> None:
    vehicle = session.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise ValueError(f"Vehicle {vehicle_id} does not exist.")
    title = vehicle.display_title
    session.delete(vehicle)
    session.flush()
    log_activity(session, "vehicle_deleted", f"Vehicle '{title}' deleted.")


def list_vehicles(
    session: Session, search: str | None = None, status: str | None = None
) -> list[Vehicle]:
    statement = select(Vehicle)
    condition = _search_filter(
        (Vehicle.make, Vehicle.model, Vehicle.vehicle_type, Vehicle.description), search
    )
    if condition is not None:
        statement = statement.where(condition)
    if status and status.lower() != "all":
        statement = statement.where(Vehicle.status == _validate_status(status))
    statement = statement.order_by(Vehicle.year.desc(), func.lower(Vehicle.make), Vehicle.id)
    return list(session.scalars(statement))


# --------------------------------------------------------------------------
# CSV import (legacy schemas)
# --------------------------------------------------------------------------

def _read_csv_rows(path: str | Path, required_headers: tuple[str, ...]):
    file_path = Path(path)
    if not file_path.is_file():
        raise ValueError(f"CSV file not found: {file_path}")
    with file_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        headers = [(_text(header)) for header in (reader.fieldnames or [])]
        missing = [header for header in required_headers if header not in headers]
        if missing:
            raise ValueError(
                "CSV is missing required column(s): " + ", ".join(missing)
            )
        rows = list(reader)
    return file_path, rows


def _is_blank_row(row: dict) -> bool:
    return not any(_text(value) for value in row.values() if value is not None)


def _finish_import(
    session: Session,
    *,
    source_file: Path,
    kind: str,
    rows_total: int,
    rows_imported: int,
    errors: list[str],
) -> ImportBatch:
    batch = ImportBatch(
        source_file=str(source_file),
        kind=kind,
        rows_total=rows_total,
        rows_imported=rows_imported,
        rows_skipped=len(errors),
        errors="\n".join(errors),
    )
    session.add(batch)
    session.flush()
    log_activity(
        session,
        "csv_imported",
        f"Imported {rows_imported} of {rows_total} {kind} row(s) "
        f"from {source_file.name}; {len(errors)} skipped.",
    )
    return batch


def import_items_csv(session: Session, path: str | Path) -> ImportBatch:
    file_path, rows = _read_csv_rows(path, ITEM_HEADERS)
    errors: list[str] = []
    imported = 0
    total = 0
    for line_number, row in enumerate(rows, start=2):
        if _is_blank_row(row):
            continue
        total += 1
        try:
            title = _text(row.get("Title"))
            if not title:
                raise ValueError("Title is required.")
            product = Product(
                title=title,
                price=_parse_price(row.get("Price"), required=True),
                category=_text(row.get("Category")),
                condition=_text(row.get("Condition")),
                brand=_text(row.get("Brand")),
                description=_text(row.get("Description")),
                location=_text(row.get("Location")),
                photos_folder=_text(row.get("Photos Folder")),
                photos_names=_text(row.get("Photos Names")),
                status="draft",
            )
            product.groups = _resolve_groups(session, row.get("Groups"))
            session.add(product)
            session.flush()
            imported += 1
        except ValueError as error:
            errors.append(f"Row {line_number}: {error}")
    return _finish_import(
        session,
        source_file=file_path,
        kind="items",
        rows_total=total,
        rows_imported=imported,
        errors=errors,
    )


def import_vehicles_csv(session: Session, path: str | Path) -> ImportBatch:
    file_path, rows = _read_csv_rows(path, VEHICLE_HEADERS)
    errors: list[str] = []
    imported = 0
    total = 0
    for line_number, row in enumerate(rows, start=2):
        if _is_blank_row(row):
            continue
        total += 1
        try:
            make = _text(row.get("Make"))
            model = _text(row.get("Model"))
            if not make and not model:
                raise ValueError("Make or Model is required.")
            year = _parse_int(row.get("Year"), "Year")
            if year is not None and not 1900 <= year <= 2100:
                raise ValueError("Year must be between 1900 and 2100.")
            mileage = _parse_int(row.get("Mileage"), "Mileage")
            if mileage is not None and mileage < 0:
                raise ValueError("Mileage cannot be negative.")
            vehicle = Vehicle(
                vehicle_type=_text(row.get("Vehicle Type")),
                year=year,
                make=make,
                model=model,
                mileage=mileage,
                fuel_type=_text(row.get("Fuel Type")),
                price=_parse_price(row.get("Price"), required=True),
                description=_text(row.get("Description")),
                location=_text(row.get("Location")),
                photos_folder=_text(row.get("Photos Folder")),
                photos_names=_text(row.get("Photos Names")),
                status="draft",
            )
            vehicle.groups = _resolve_groups(session, row.get("Groups"))
            session.add(vehicle)
            session.flush()
            imported += 1
        except ValueError as error:
            errors.append(f"Row {line_number}: {error}")
    return _finish_import(
        session,
        source_file=file_path,
        kind="vehicles",
        rows_total=total,
        rows_imported=imported,
        errors=errors,
    )


def list_import_batches(session: Session, limit: int = 20) -> list[ImportBatch]:
    statement = (
        select(ImportBatch)
        .order_by(ImportBatch.created_at.desc(), ImportBatch.id.desc())
        .limit(limit)
    )
    return list(session.scalars(statement))


# --------------------------------------------------------------------------
# Images (references only — originals are never copied or deleted)
# --------------------------------------------------------------------------

def register_image(
    session: Session,
    path: str | Path,
    product_id: int | None = None,
    vehicle_id: int | None = None,
) -> Image:
    file_path = Path(path).expanduser()
    if file_path.suffix.lower() not in IMAGE_EXTENSIONS:
        allowed = ", ".join(sorted(ext.lstrip(".") for ext in IMAGE_EXTENSIONS))
        raise ValueError(f"Unsupported image type '{file_path.suffix}'. Allowed: {allowed}.")
    if not file_path.is_file():
        raise ValueError(f"Image file not found: {file_path}")
    resolved = str(file_path.resolve())
    existing = session.scalar(select(Image).where(Image.file_path == resolved))
    if existing is not None:
        raise ValueError(f"Image already in the library: {file_path.name}")
    image = Image(
        file_path=resolved,
        file_name=file_path.name,
        size_bytes=file_path.stat().st_size,
    )
    session.add(image)
    session.flush()
    if product_id is not None or vehicle_id is not None:
        assign_image(session, image.id, product_id=product_id, vehicle_id=vehicle_id)
    log_activity(session, "image_added", f"Image '{image.file_name}' added to the library.")
    return image


def list_images(session: Session) -> list[Image]:
    return list(
        session.scalars(select(Image).order_by(func.lower(Image.file_name), Image.id))
    )


def assign_image(
    session: Session,
    image_id: int,
    product_id: int | None = None,
    vehicle_id: int | None = None,
) -> Image:
    image = session.get(Image, image_id)
    if image is None:
        raise ValueError(f"Image {image_id} does not exist.")
    if product_id is not None and vehicle_id is not None:
        raise ValueError("Assign an image to a product or a vehicle, not both.")
    if product_id is not None and session.get(Product, product_id) is None:
        raise ValueError(f"Product {product_id} does not exist.")
    if vehicle_id is not None and session.get(Vehicle, vehicle_id) is None:
        raise ValueError(f"Vehicle {vehicle_id} does not exist.")
    image.product_id = product_id
    image.vehicle_id = vehicle_id
    session.flush()
    return image


def delete_image(session: Session, image_id: int) -> None:
    """Remove the library record only — the file on disk is never deleted."""
    image = session.get(Image, image_id)
    if image is None:
        raise ValueError(f"Image {image_id} does not exist.")
    name = image.file_name
    session.delete(image)
    session.flush()
    log_activity(session, "image_removed", f"Image '{name}' removed from the library.")


# --------------------------------------------------------------------------
# Publishing queue — manual checklist only, never posts to Facebook
# --------------------------------------------------------------------------

def add_to_queue(
    session: Session,
    product_id: int | None = None,
    vehicle_id: int | None = None,
    note: str = "",
) -> QueueJob:
    if (product_id is None) == (vehicle_id is None):
        raise ValueError("Choose exactly one product or vehicle for the queue.")
    if product_id is not None:
        product = session.get(Product, product_id)
        if product is None:
            raise ValueError(f"Product {product_id} does not exist.")
        title = product.title
    else:
        vehicle = session.get(Vehicle, vehicle_id)
        if vehicle is None:
            raise ValueError(f"Vehicle {vehicle_id} does not exist.")
        title = vehicle.display_title
    job = QueueJob(
        product_id=product_id,
        vehicle_id=vehicle_id,
        title=title,
        status="pending",
        note=_text(note),
    )
    session.add(job)
    session.flush()
    log_activity(session, "queue_added", f"'{title}' added to the publishing checklist.")
    return job


def list_queue(session: Session, status: str | None = None) -> list[QueueJob]:
    statement = select(QueueJob)
    if status and status.lower() != "all":
        statement = statement.where(QueueJob.status == status.lower())
    statement = statement.order_by(QueueJob.created_at.desc(), QueueJob.id.desc())
    return list(session.scalars(statement))


def _finish_job(session: Session, job_id: int, status: str, action: str) -> QueueJob:
    job = session.get(QueueJob, job_id)
    if job is None:
        raise ValueError(f"Queue job {job_id} does not exist.")
    if job.status != "pending":
        raise ValueError(f"Queue job '{job.title}' is already {job.status}.")
    job.status = status
    job.completed_at = _now()
    session.flush()
    log_activity(session, action, f"Checklist item '{job.title}' marked {status}.")
    return job


def complete_job(session: Session, job_id: int) -> QueueJob:
    job = _finish_job(session, job_id, "completed", "queue_completed")
    # Marking a checklist item done means the user posted it themselves, so
    # record the listing as published for renewal tracking.
    if job.product_id is not None or job.vehicle_id is not None:
        mark_published(
            session, product_id=job.product_id, vehicle_id=job.vehicle_id
        )
    return job


def cancel_job(session: Session, job_id: int) -> QueueJob:
    return _finish_job(session, job_id, "cancelled", "queue_cancelled")


# --------------------------------------------------------------------------
# Account labels (labels only — no passwords or sessions)
# --------------------------------------------------------------------------

def list_account_labels(session: Session) -> list[AccountLabel]:
    return list(
        session.scalars(
            select(AccountLabel).order_by(func.lower(AccountLabel.label))
        )
    )


def create_account_label(session: Session, label: str, note: str = "") -> AccountLabel:
    cleaned = _text(label)
    if not cleaned:
        raise ValueError("Account label is required.")
    existing = session.scalar(
        select(AccountLabel).where(func.lower(AccountLabel.label) == cleaned.lower())
    )
    if existing is not None:
        raise ValueError(f"An account label {existing.label!r} already exists.")
    account = AccountLabel(label=cleaned, note=_text(note))
    session.add(account)
    session.flush()
    log_activity(session, "account_label_created", f"Account label '{cleaned}' added.")
    return account


def delete_account_label(session: Session, account_id: int) -> None:
    account = session.get(AccountLabel, account_id)
    if account is None:
        raise ValueError(f"Account label {account_id} does not exist.")
    label = account.label
    session.delete(account)
    session.flush()
    log_activity(session, "account_label_deleted", f"Account label '{label}' deleted.")


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------

def get_setting(session: Session, key: str, default: str = "") -> str:
    setting = session.get(Setting, key)
    return setting.value if setting is not None else default


def set_setting(session: Session, key: str, value: str) -> Setting:
    cleaned_key = _text(key)
    if not cleaned_key:
        raise ValueError("Setting key is required.")
    setting = session.get(Setting, cleaned_key)
    if setting is None:
        setting = Setting(key=cleaned_key, value=_text(value))
        session.add(setting)
    else:
        setting.value = _text(value)
    session.flush()
    return setting



# --------------------------------------------------------------------------
# Listing templates
# --------------------------------------------------------------------------

def _validate_template_kind(value: Any) -> str:
    kind = _text(value).lower() or "both"
    if kind not in TEMPLATE_KINDS:
        raise ValueError(
            f"Template kind must be one of: {', '.join(TEMPLATE_KINDS)} (got {value!r})."
        )
    return kind


def _template_values(name, kind, title_template, description_template, data):
    values = dict(data or {})
    if name is not None:
        values["name"] = name
    if kind is not None:
        values["kind"] = kind
    if title_template is not None:
        values["title_template"] = title_template
    if description_template is not None:
        values["description_template"] = description_template
    return values


def _check_template_name(session: Session, name: str, exclude_id: int | None = None) -> str:
    cleaned = _text(name)
    if not cleaned:
        raise ValueError("Template name is required.")
    existing = session.scalar(
        select(Template).where(func.lower(Template.name) == cleaned.lower())
    )
    if existing is not None and existing.id != exclude_id:
        raise ValueError(f"A template named {existing.name!r} already exists.")
    return cleaned


def create_template(
    session: Session,
    name: str | dict | None = None,
    kind: str | None = None,
    title_template: str | None = None,
    description_template: str | None = None,
    data: dict | None = None,
) -> Template:
    if isinstance(name, dict):
        data = name
        name = None
    values = _template_values(name, kind, title_template, description_template, data)
    template = Template(
        name=_check_template_name(session, values.get("name")),
        kind=_validate_template_kind(values.get("kind")),
        title_template=str(values.get("title_template") or ""),
        description_template=str(values.get("description_template") or ""),
    )
    session.add(template)
    session.flush()
    log_activity(session, "template_created", f"Template '{template.name}' created.")
    return template


def get_template(session: Session, template_id: int) -> Template | None:
    return session.get(Template, template_id)


def list_templates(session: Session, kind: str | None = None) -> list[Template]:
    """Templates usable for ``kind`` ("items"/"vehicles" include "both")."""
    statement = select(Template)
    if kind:
        wanted = _validate_template_kind(kind)
        statement = statement.where(Template.kind.in_((wanted, "both")))
    statement = statement.order_by(func.lower(Template.name), Template.id)
    return list(session.scalars(statement))


def update_template(
    session: Session,
    template_id: int,
    data: dict | None = None,
    *,
    name: str | None = None,
    kind: str | None = None,
    title_template: str | None = None,
    description_template: str | None = None,
) -> Template:
    template = session.get(Template, template_id)
    if template is None:
        raise ValueError(f"Template {template_id} does not exist.")
    values = _template_values(name, kind, title_template, description_template, data)
    if "name" in values:
        template.name = _check_template_name(session, values["name"], exclude_id=template.id)
    if "kind" in values:
        template.kind = _validate_template_kind(values["kind"])
    if "title_template" in values:
        template.title_template = str(values["title_template"] or "")
    if "description_template" in values:
        template.description_template = str(values["description_template"] or "")
    session.flush()
    log_activity(session, "template_updated", f"Template '{template.name}' updated.")
    return template


def delete_template(session: Session, template_id: int) -> None:
    template = session.get(Template, template_id)
    if template is None:
        raise ValueError(f"Template {template_id} does not exist.")
    name = template.name
    session.delete(template)
    session.flush()
    log_activity(session, "template_deleted", f"Template '{name}' deleted.")


def _listing_field(listing: Any, field: str) -> Any:
    if isinstance(listing, dict):
        return listing.get(field)
    return getattr(listing, field, None)


def _format_template_price(value: Any) -> str:
    if value is None or value == "":
        return ""
    try:
        price = float(value)
    except (TypeError, ValueError):
        return str(value)
    if price.is_integer():
        return str(int(price))
    return f"{price:.2f}".rstrip("0").rstrip(".")


def _render_text(template_text: str, values: dict[str, str]) -> str:
    def substitute(match: re.Match) -> str:
        key = match.group(1)
        # Unknown placeholders are left exactly as written.
        return values[key] if key in values else match.group(0)

    rendered = re.sub(r"\{([a-z_]+)\}", substitute, template_text or "")
    lines = []
    for line in rendered.splitlines():
        line = re.sub(r"[ \t]{2,}", " ", line)
        line = re.sub(r" +([,.;:!?])", r"\1", line)
        lines.append(line.strip())
    return "\n".join(lines).strip()


def render_template(template: Template, listing: Any) -> tuple[str, str]:
    """Render (title, description) for a product or vehicle.

    Missing values become empty strings; unknown placeholders stay as-is.
    """
    is_vehicle = isinstance(listing, Vehicle) or (
        _listing_field(listing, "make") is not None
        or _listing_field(listing, "model") is not None
    )
    if is_vehicle:
        year = _listing_field(listing, "year")
        make = _text(_listing_field(listing, "make"))
        model = _text(_listing_field(listing, "model"))
        title = " ".join(
            part for part in (str(year) if year else "", make, model) if part
        ).strip()
        mileage = _listing_field(listing, "mileage")
        values = {
            "title": title,
            "year": str(year) if year else "",
            "make": make,
            "model": model,
            "mileage": "" if mileage is None else str(mileage),
            "fuel_type": _text(_listing_field(listing, "fuel_type")),
            "vehicle_type": _text(_listing_field(listing, "vehicle_type")),
            "price": _format_template_price(_listing_field(listing, "price")),
            "location": _text(_listing_field(listing, "location")),
        }
    else:
        values = {
            "title": _text(_listing_field(listing, "title")),
            "brand": _text(_listing_field(listing, "brand")),
            "category": _text(_listing_field(listing, "category")),
            "condition": _text(_listing_field(listing, "condition")),
            "price": _format_template_price(_listing_field(listing, "price")),
            "location": _text(_listing_field(listing, "location")),
        }
    return (
        _render_text(template.title_template, values),
        _render_text(template.description_template, values),
    )


def apply_template(
    session: Session,
    template_id: int,
    product_id: int | None = None,
    vehicle_id: int | None = None,
) -> tuple[str, str]:
    """Render a template onto a listing and save it.

    Products get the rendered title and description; vehicles have no title
    column, so only the description is saved and the rendered title is
    returned for display.
    """
    if (product_id is None) == (vehicle_id is None):
        raise ValueError("Choose exactly one product or vehicle to apply the template to.")
    template = session.get(Template, template_id)
    if template is None:
        raise ValueError(f"Template {template_id} does not exist.")
    if product_id is not None:
        listing = session.get(Product, product_id)
        if listing is None:
            raise ValueError(f"Product {product_id} does not exist.")
        title, description = render_template(template, listing)
        if title:
            listing.title = title
        listing.description = description
        label = listing.title
    else:
        listing = session.get(Vehicle, vehicle_id)
        if listing is None:
            raise ValueError(f"Vehicle {vehicle_id} does not exist.")
        title, description = render_template(template, listing)
        listing.description = description
        label = listing.display_title
    session.flush()
    log_activity(
        session, "template_applied",
        f"Template '{template.name}' applied to '{label}'.",
    )
    return title, description


_DEFAULT_TEMPLATES = (
    {
        "name": "Standard item",
        "kind": "items",
        "title_template": "{brand} {title} - {condition}",
        "description_template": (
            "{title} for sale in {location}.\n"
            "Condition: {condition}. Category: {category}.\n"
            "Price: {price}. Message me if you are interested."
        ),
    },
    {
        "name": "Vehicle standard",
        "kind": "vehicles",
        "title_template": "{year} {make} {model}",
        "description_template": (
            "{title} for sale in {location}.\n"
            "Mileage: {mileage}. Fuel: {fuel_type}.\n"
            "Price: {price}. Message me to arrange a viewing."
        ),
    },
    {
        "name": "Simple description",
        "kind": "both",
        "title_template": "{title}",
        "description_template": (
            "{title} available in {location} for {price}. "
            "Message me for more details."
        ),
    },
)


def ensure_default_templates(session: Session) -> list[Template]:
    """Seed starter templates once; safe to call on every startup."""
    existing = list_templates(session)
    if existing:
        return existing
    created = [create_template(session, data=dict(values)) for values in _DEFAULT_TEMPLATES]
    return created


# --------------------------------------------------------------------------
# Renewal tracking
# --------------------------------------------------------------------------

def _normalise_when(when: datetime | None) -> datetime:
    moment = when or _now()
    if moment.tzinfo is not None:
        moment = moment.astimezone(timezone.utc).replace(tzinfo=None)
    return moment


def _resolve_listing(session: Session, product_id, vehicle_id):
    if (product_id is None) == (vehicle_id is None):
        raise ValueError("Choose exactly one product or vehicle.")
    if product_id is not None:
        listing = session.get(Product, product_id)
        if listing is None:
            raise ValueError(f"Product {product_id} does not exist.")
        return listing, listing.title
    listing = session.get(Vehicle, vehicle_id)
    if listing is None:
        raise ValueError(f"Vehicle {vehicle_id} does not exist.")
    return listing, listing.display_title


def mark_published(
    session: Session,
    product_id: int | None = None,
    vehicle_id: int | None = None,
    when: datetime | None = None,
):
    listing, label = _resolve_listing(session, product_id, vehicle_id)
    listing.status = "published"
    listing.published_at = _normalise_when(when)
    session.flush()
    log_activity(session, "listing_published", f"'{label}' marked as published.")
    return listing


def mark_renewed(
    session: Session,
    product_id: int | None = None,
    vehicle_id: int | None = None,
    when: datetime | None = None,
):
    listing, label = _resolve_listing(session, product_id, vehicle_id)
    listing.last_renewed_at = _normalise_when(when)
    session.flush()
    log_activity(session, "listing_renewed", f"'{label}' marked as renewed.")
    return listing


def renewal_days(session: Session) -> int:
    raw = get_setting(session, "renewal_days", str(DEFAULT_RENEWAL_DAYS))
    return validate_renewal_days(raw)


def validate_renewal_days(value: Any) -> int:
    days = _parse_int(value, "Renewal days", required=True)
    if days is None or days <= 0:
        raise ValueError("Renewal days must be a positive whole number.")
    return days


def stale_listings(
    session: Session, days: int | None = None
) -> dict[str, list]:
    """Published listings due for renewal, oldest first.

    A listing is stale when the later of published/renewed is at least
    ``days`` old (default: the ``renewal_days`` setting, else 7). Published
    listings with no recorded date count as stale (unknown age).
    """
    threshold = renewal_days(session) if days is None else validate_renewal_days(days)
    cutoff = _now() - timedelta(days=threshold)

    def collect(model) -> list:
        listings = list(
            session.scalars(select(model).where(model.status == "published"))
        )
        stale = []
        for listing in listings:
            dates = [d for d in (listing.published_at, listing.last_renewed_at) if d]
            last = max(dates) if dates else None
            if last is None or last <= cutoff:
                listing.renewal_age_days = (  # type: ignore[attr-defined]
                    None if last is None else (_now() - last).days
                )
                stale.append((last or datetime.min, listing))
        stale.sort(key=lambda pair: pair[0])
        return [listing for _last, listing in stale]

    return {"products": collect(Product), "vehicles": collect(Vehicle)}


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------

def dashboard_stats(session: Session) -> dict[str, Any]:
    def count(model, *conditions) -> int:
        statement = select(func.count()).select_from(model)
        for condition in conditions:
            statement = statement.where(condition)
        return int(session.scalar(statement) or 0)

    return {
        "products": count(Product),
        "vehicles": count(Vehicle),
        "groups": count(Group),
        "images": count(Image),
        "queue_pending": count(QueueJob, QueueJob.status == "pending"),
        "renewals_due": sum(len(v) for v in stale_listings(session).values()),
        "recent_activity": list_activity(session, limit=8),
    }
