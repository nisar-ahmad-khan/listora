"""Facebook Shops / Commerce Manager catalogue feed export.

Listora only *generates* a feed CSV locally. The user uploads it themselves
through Meta Commerce Manager (Catalogue -> Data sources -> Add items) —
the official channel. Nothing here talks to Facebook, automates a browser,
or posts listings.

Meta requires every catalogue row to carry a product ``link``/``url`` and a
publicly reachable ``image_link``/``image[0].url``, so the export needs two
settings (edited on the Catalogue Export page):

- ``catalogue_link_base`` — base URL for product links; each row's link is
  ``<base>/<feed id>``. Required: export raises ``ValueError`` without it.
- ``catalogue_image_base`` — optional base URL where the user's photos are
  hosted; a row's image URL becomes ``<base>/<image file name>`` unless an
  assigned image already has an http(s) path, which is used as-is.
- ``currency_code`` — ISO currency code for prices (default ``PKR``).

Rows that cannot form a valid catalogue entry (missing title/make+model,
missing or non-positive price, no resolvable image URL) are skipped and
reported in the returned summary, never guessed. Archived listings are
excluded. Functions flush but do not commit — the caller owns the
transaction, matching ``services.py``.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from . import services
from .database import Image, Product, Vehicle

ITEM_COLUMNS = (
    "id",
    "title",
    "description",
    "availability",
    "condition",
    "price",
    "link",
    "image_link",
    "brand",
    "google_product_category",
)

VEHICLE_COLUMNS = (
    "vehicle_id",
    "title",
    "description",
    "url",
    "image[0].url",
    "make",
    "model",
    "year",
    "mileage.value",
    "mileage.unit",
    "price",
    "availability",
)


# --------------------------------------------------------------------------
# Settings / shared helpers
# --------------------------------------------------------------------------

def _export_settings(session: Session) -> tuple[str, str, str]:
    """Return (currency_code, link_base, image_base), validating link base."""
    currency_code = (
        services.get_setting(session, "currency_code", "PKR").strip().upper() or "PKR"
    )
    link_base = services.get_setting(session, "catalogue_link_base").strip()
    image_base = services.get_setting(session, "catalogue_image_base").strip()
    if not link_base:
        raise ValueError(
            "Set the product link base URL on the Catalogue Export page first. "
            "Meta requires a product link for every catalogue item, and "
            "Listora builds each link from that base URL."
        )
    return currency_code, link_base, image_base


def _feed_link(link_base: str, feed_id: str) -> str:
    return f"{link_base.rstrip('/')}/{feed_id}"


def _format_price(price: float, currency_code: str) -> str:
    return f"{price:.2f} {currency_code}"


def _resolve_image_url(images: list[Image], image_base: str) -> str | None:
    """First hosted (http/https) assigned image wins; otherwise fall back to
    ``<image_base>/<file name>`` of the first assigned image, if a base is set."""
    ordered = sorted(images, key=lambda image: image.id or 0)
    for image in ordered:
        path = (image.file_path or "").strip()
        if path.lower().startswith(("http://", "https://")):
            return path
    if image_base and ordered:
        first = ordered[0]
        file_name = (first.file_name or "").strip() or Path(first.file_path).name
        if file_name:
            return f"{image_base.rstrip('/')}/{file_name}"
    return None


def _map_condition(condition: str) -> str:
    """Map a free-text Marketplace condition to Meta's catalogue values."""
    text = (condition or "").strip().lower()
    if "refurb" in text:
        return "refurbished"
    if "like new" in text:
        return "used"
    if "new" in text:
        return "new"
    return "used"


def _write_feed(output_path: str | Path, columns: tuple[str, ...],
                rows: list[dict[str, Any]]) -> Path:
    path = Path(output_path).expanduser()
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=columns,
                                quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _finish(session: Session, kind: str, path: Path,
            exported: int, errors: list[str]) -> dict[str, Any]:
    services.log_activity(
        session,
        "catalogue_export",
        f"Exported {exported} {kind} catalogue row(s) to {path.name}; "
        f"{len(errors)} skipped.",
    )
    return {
        "exported": exported,
        "skipped": len(errors),
        "errors": errors,
        "path": str(path),
    }


# --------------------------------------------------------------------------
# Items feed (Meta product catalogue)
# --------------------------------------------------------------------------

def _item_row(product: Product, currency_code: str, link_base: str,
              image_base: str) -> tuple[dict[str, Any] | None, str | None]:
    """Build one feed row, or return (None, skip reason)."""
    title = (product.title or "").strip()
    label = f"Product '{title}'" if title else f"Product #{product.id}"
    if not title:
        return None, f"{label} skipped: title is missing."
    if product.price is None or product.price <= 0:
        return None, f"{label} skipped: price is missing or not positive."
    image_link = _resolve_image_url(product.images, image_base)
    if not image_link:
        return None, (
            f"{label} skipped: no image URL. Assign an image with an "
            "http(s) path, or set the image base URL on the Catalogue "
            "Export page so hosted photos can be linked."
        )
    feed_id = f"LISTORA-P{product.id}"
    description = (product.description or "").strip() or title
    return {
        "id": feed_id,
        "title": title,
        "description": description,
        "availability": "in stock",
        "condition": _map_condition(product.condition),
        "price": _format_price(product.price, currency_code),
        "link": _feed_link(link_base, feed_id),
        "image_link": image_link,
        "brand": product.brand or "",
        "google_product_category": product.category or "",
    }, None


def export_items_catalogue(session: Session,
                           output_path: str | Path) -> dict[str, Any]:
    """Write a Meta product catalogue CSV for all non-archived products."""
    currency_code, link_base, image_base = _export_settings(session)
    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    for product in services.list_products(session):
        if product.status == "archived":
            continue
        row, error = _item_row(product, currency_code, link_base, image_base)
        if error:
            errors.append(error)
        else:
            rows.append(row)
    path = _write_feed(output_path, ITEM_COLUMNS, rows)
    return _finish(session, "items", path, len(rows), errors)


# --------------------------------------------------------------------------
# Vehicles feed (Meta vehicle catalogue)
# --------------------------------------------------------------------------

def _vehicle_title(vehicle: Vehicle) -> str:
    parts = [
        str(vehicle.year) if vehicle.year else "",
        (vehicle.make or "").strip(),
        (vehicle.model or "").strip(),
    ]
    return " ".join(part for part in parts if part).strip() or f"Vehicle {vehicle.id}"


def _vehicle_row(vehicle: Vehicle, currency_code: str, link_base: str,
                 image_base: str) -> tuple[dict[str, Any] | None, str | None]:
    """Build one feed row, or return (None, skip reason)."""
    title = _vehicle_title(vehicle)
    label = f"Vehicle '{title}'"
    if not (vehicle.make or "").strip() and not (vehicle.model or "").strip():
        return None, f"{label} skipped: make and model are both missing."
    if vehicle.price is None or vehicle.price <= 0:
        return None, f"{label} skipped: price is missing or not positive."
    image_url = _resolve_image_url(vehicle.images, image_base)
    if not image_url:
        return None, (
            f"{label} skipped: no image URL. Assign an image with an "
            "http(s) path, or set the image base URL on the Catalogue "
            "Export page so hosted photos can be linked."
        )
    feed_id = f"LISTORA-V{vehicle.id}"
    description = (vehicle.description or "").strip() or title
    return {
        "vehicle_id": feed_id,
        "title": title,
        "description": description,
        "url": _feed_link(link_base, feed_id),
        "image[0].url": image_url,
        "make": vehicle.make or "",
        "model": vehicle.model or "",
        "year": vehicle.year if vehicle.year is not None else "",
        "mileage.value": vehicle.mileage if vehicle.mileage is not None else "",
        "mileage.unit": "KM",
        "price": _format_price(vehicle.price, currency_code),
        "availability": "available",
    }, None


def export_vehicles_catalogue(session: Session,
                              output_path: str | Path) -> dict[str, Any]:
    """Write a Meta vehicle catalogue CSV for all non-archived vehicles."""
    currency_code, link_base, image_base = _export_settings(session)
    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    for vehicle in services.list_vehicles(session):
        if vehicle.status == "archived":
            continue
        row, error = _vehicle_row(vehicle, currency_code, link_base, image_base)
        if error:
            errors.append(error)
        else:
            rows.append(row)
    path = _write_feed(output_path, VEHICLE_COLUMNS, rows)
    return _finish(session, "vehicles", path, len(rows), errors)
