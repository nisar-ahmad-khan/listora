"""Template + renewal-tracking tests against a temporary database.

Never imports desktop_app or the legacy helpers.
"""

import sqlite3
from datetime import datetime, timedelta

import pytest
from sqlalchemy import inspect

from marketplace_manager import services
from marketplace_manager.database import (
    _now,
    get_engine,
    get_session_factory,
    init_db,
)


@pytest.fixture()
def session(tmp_path):
    engine = get_engine(tmp_path / "data")
    init_db(engine)
    factory = get_session_factory(engine)
    with factory() as db_session:
        yield db_session
        db_session.commit()


def make_product(session, **overrides):
    data = {
        "title": "Wooden Chair",
        "price": 8500,
        "brand": "OakCo",
        "category": "Furniture",
        "condition": "Used - good",
        "location": "Lahore",
    }
    data.update(overrides)
    return services.create_product(session, data)


def make_vehicle(session, **overrides):
    data = {
        "vehicle_type": "Motorcycle",
        "year": 2016,
        "make": "Kawasaki",
        "model": "KX250F",
        "mileage": 1250,
        "fuel_type": "Gasoline",
        "price": 450000,
        "location": "Karachi",
    }
    data.update(overrides)
    return services.create_vehicle(session, data)


# ---------------------------------------------------------------- templates

def test_template_crud_duplicate_and_kind_filter(session):
    item_tpl = services.create_template(
        session, name="Item pitch", kind="items",
        title_template="{brand} {title}", description_template="For sale: {title}",
    )
    services.create_template(session, name="Bike pitch", kind="vehicles",
                             title_template="{year} {make}")
    services.create_template(session, name="Generic", kind="both",
                             title_template="{title}")

    assert [t.name for t in services.list_templates(session)] == [
        "Bike pitch", "Generic", "Item pitch",
    ]
    # Kind filter returns templates usable for that kind (includes "both").
    assert [t.name for t in services.list_templates(session, kind="items")] == [
        "Generic", "Item pitch",
    ]
    assert [t.name for t in services.list_templates(session, kind="vehicles")] == [
        "Bike pitch", "Generic",
    ]

    with pytest.raises(ValueError, match="already exists"):
        services.create_template(session, name="item pitch", kind="items")
    with pytest.raises(ValueError, match="name is required"):
        services.create_template(session, name="  ")
    with pytest.raises(ValueError, match="kind must be one of"):
        services.create_template(session, name="Bad", kind="cars")

    updated = services.update_template(
        session, item_tpl.id, title_template="{title} ({condition})"
    )
    assert updated.title_template == "{title} ({condition})"
    assert services.get_template(session, item_tpl.id).name == "Item pitch"
    with pytest.raises(ValueError, match="already exists"):
        services.update_template(session, item_tpl.id, name="Generic")

    services.delete_template(session, item_tpl.id)
    assert services.get_template(session, item_tpl.id) is None
    with pytest.raises(ValueError, match="does not exist"):
        services.delete_template(session, item_tpl.id)


def test_render_template_item_placeholders(session):
    product = make_product(session)
    template = services.create_template(
        session, name="T", kind="items",
        title_template="{brand} {title} - {condition}",
        description_template="{title} in {location} for {price}. {unknown} stays.",
    )
    title, description = services.render_template(template, product)
    assert title == "OakCo Wooden Chair - Used - good"
    assert description == "Wooden Chair in Lahore for 8500. {unknown} stays."


def test_render_template_vehicle_and_missing_values(session):
    vehicle = make_vehicle(session, mileage=None, location="", price=2500.50)
    template = services.create_template(
        session, name="V", kind="vehicles",
        title_template="{year} {make} {model}",
        description_template="{title}: {mileage} km, {fuel_type}, {price}, {location}",
    )
    title, description = services.render_template(template, vehicle)
    assert title == "2016 Kawasaki KX250F"
    # Missing mileage/location collapse away; price drops trailing zero.
    assert description == "2016 Kawasaki KX250F: km, Gasoline, 2500.5,"


def test_apply_template_product_and_vehicle(session):
    product = make_product(session)
    vehicle = make_vehicle(session)
    item_tpl = services.create_template(
        session, name="Item", kind="items",
        title_template="{brand} {title}", description_template="Buy {title} now",
    )
    vehicle_tpl = services.create_template(
        session, name="Vehicle", kind="vehicles",
        title_template="{year} {make} {model}",
        description_template="{title} - {mileage} km",
    )

    title, description = services.apply_template(
        session, item_tpl.id, product_id=product.id
    )
    assert (title, description) == ("OakCo Wooden Chair", "Buy Wooden Chair now")
    saved = services.get_product(session, product.id)
    assert saved.title == "OakCo Wooden Chair"
    assert saved.description == "Buy Wooden Chair now"

    title, description = services.apply_template(
        session, vehicle_tpl.id, vehicle_id=vehicle.id
    )
    assert title == "2016 Kawasaki KX250F"
    assert description == "2016 Kawasaki KX250F - 1250 km"
    assert services.get_vehicle(session, vehicle.id).description == description

    actions = [entry.action for entry in services.list_activity(session)]
    assert actions.count("template_applied") == 2
    with pytest.raises(ValueError, match="exactly one"):
        services.apply_template(session, item_tpl.id)


def test_ensure_default_templates_idempotent(session):
    first = services.ensure_default_templates(session)
    assert [t.name for t in first] == [
        "Simple description", "Standard item", "Vehicle standard",
    ] or len(first) == 3
    second = services.ensure_default_templates(session)
    assert len(second) == 3
    assert len(services.list_templates(session)) == 3


# ---------------------------------------------------------------- renewals

def test_mark_published_and_renewed(session):
    product = make_product(session)
    when = _now() - timedelta(days=10)
    services.mark_published(session, product_id=product.id, when=when)
    saved = services.get_product(session, product.id)
    assert saved.status == "published"
    assert saved.published_at == when

    renewed_at = _now() - timedelta(days=1)
    services.mark_renewed(session, product_id=product.id, when=renewed_at)
    assert services.get_product(session, product.id).last_renewed_at == renewed_at

    actions = [entry.action for entry in services.list_activity(session)]
    assert "listing_published" in actions
    assert "listing_renewed" in actions
    with pytest.raises(ValueError, match="exactly one"):
        services.mark_published(session)


def test_stale_listings_fresh_stale_and_unknown(session):
    fresh = make_product(session, title="Fresh")
    stale = make_product(session, title="Stale")
    renewed = make_product(session, title="Renewed")
    unknown = make_product(session, title="Unknown age")
    draft = make_product(session, title="Draft")
    vehicle = make_vehicle(session)

    services.mark_published(session, product_id=fresh.id,
                            when=_now() - timedelta(days=2))
    services.mark_published(session, product_id=stale.id,
                            when=_now() - timedelta(days=10))
    services.mark_published(session, product_id=renewed.id,
                            when=_now() - timedelta(days=30))
    services.mark_renewed(session, product_id=renewed.id,
                          when=_now() - timedelta(days=1))
    services.update_product(session, unknown.id, {"status": "published"})
    services.mark_published(session, vehicle_id=vehicle.id,
                            when=_now() - timedelta(days=9))

    result = services.stale_listings(session, days=7)
    assert [p.title for p in result["products"]] == ["Unknown age", "Stale"]
    assert [v.id for v in result["vehicles"]] == [vehicle.id]
    assert draft.id not in [p.id for p in result["products"]]

    # A wider window clears the dated ones; unknown age stays stale.
    result = services.stale_listings(session, days=30)
    assert [p.title for p in result["products"]] == ["Unknown age"]
    assert result["vehicles"] == []


def test_renewal_days_setting_respected_and_validated(session):
    product = make_product(session)
    services.mark_published(session, product_id=product.id,
                            when=_now() - timedelta(days=5))

    assert services.stale_listings(session)["products"] == []  # default 7
    services.set_setting(session, "renewal_days", "3")
    assert [p.id for p in services.stale_listings(session)["products"]] == [
        product.id
    ]
    assert services.dashboard_stats(session)["renewals_due"] == 1

    services.set_setting(session, "renewal_days", "0")
    with pytest.raises(ValueError, match="positive"):
        services.stale_listings(session)
    with pytest.raises(ValueError, match="positive"):
        services.stale_listings(session, days=-2)


def test_complete_job_marks_listing_published(session):
    product = make_product(session, status="ready")
    job = services.add_to_queue(session, product_id=product.id)
    before = _now()
    services.complete_job(session, job.id)
    saved = services.get_product(session, product.id)
    assert saved.status == "published"
    assert saved.published_at is not None
    assert saved.published_at >= before - timedelta(seconds=5)

    # Cancelling does not publish.
    other = make_product(session, title="Other", status="ready")
    job = services.add_to_queue(session, product_id=other.id)
    services.cancel_job(session, job.id)
    assert services.get_product(session, other.id).status == "ready"


# ---------------------------------------------------------------- migration

OLD_PRODUCTS_DDL = """
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    title VARCHAR(300) NOT NULL,
    price FLOAT,
    category VARCHAR(200) NOT NULL DEFAULT '',
    condition VARCHAR(100) NOT NULL DEFAULT '',
    brand VARCHAR(200) NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    location VARCHAR(300) NOT NULL DEFAULT '',
    photos_folder VARCHAR(1000) NOT NULL DEFAULT '',
    photos_names TEXT NOT NULL DEFAULT '',
    status VARCHAR(50) NOT NULL DEFAULT 'draft',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
)
"""
OLD_VEHICLES_DDL = """
CREATE TABLE vehicles (
    id INTEGER PRIMARY KEY,
    vehicle_type VARCHAR(100) NOT NULL DEFAULT '',
    year INTEGER,
    make VARCHAR(200) NOT NULL DEFAULT '',
    model VARCHAR(200) NOT NULL DEFAULT '',
    mileage INTEGER,
    fuel_type VARCHAR(100) NOT NULL DEFAULT '',
    price FLOAT,
    description TEXT NOT NULL DEFAULT '',
    location VARCHAR(300) NOT NULL DEFAULT '',
    photos_folder VARCHAR(1000) NOT NULL DEFAULT '',
    photos_names TEXT NOT NULL DEFAULT '',
    status VARCHAR(50) NOT NULL DEFAULT 'draft',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
)
"""


def test_migration_adds_renewal_columns_and_templates(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    db_file = data_dir / "listora.db"
    stamp = datetime(2026, 12, 1, 10, 0, 0).isoformat(sep=" ")
    with sqlite3.connect(db_file) as connection:
        connection.execute(OLD_PRODUCTS_DDL)
        connection.execute(OLD_VEHICLES_DDL)
        connection.execute(
            "INSERT INTO products (id, title, status, created_at, updated_at) "
            "VALUES (1, 'Legacy Chair', 'published', ?, ?)",
            (stamp, stamp),
        )
        connection.execute(
            "INSERT INTO vehicles (id, make, model, status, created_at, updated_at) "
            "VALUES (1, 'Kawasaki', 'KX250F', 'draft', ?, ?)",
            (stamp, stamp),
        )

    engine = get_engine(data_dir)
    init_db(engine)
    init_db(engine)  # idempotent on an already-migrated database

    columns = {c["name"] for c in inspect(engine).get_columns("products")}
    assert {"published_at", "last_renewed_at"} <= columns
    columns = {c["name"] for c in inspect(engine).get_columns("vehicles")}
    assert {"published_at", "last_renewed_at"} <= columns
    assert "templates" in inspect(engine).get_table_names()

    factory = get_session_factory(engine)
    with factory() as db_session:
        product = services.get_product(db_session, 1)
        assert product.title == "Legacy Chair"  # row survives migration
        assert product.published_at is None
        # Published with no date -> stale (unknown age) after migration.
        stale = services.stale_listings(db_session)
        assert [p.id for p in stale["products"]] == [1]
        services.ensure_default_templates(db_session)
        db_session.commit()
