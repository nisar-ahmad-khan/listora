"""Catalogue export tests: Meta feed CSV generation, temp database.

These tests never import desktop_app or the legacy helpers.
"""

import csv

import pytest

from marketplace_manager import catalogue, services
from marketplace_manager.database import (
    Image,
    Vehicle,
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
        services.set_setting(
            db_session, "catalogue_link_base", "https://shop.example.com/products"
        )
        yield db_session
        db_session.commit()


def add_https_image(session, url, *, product_id=None, vehicle_id=None):
    image = Image(
        file_path=url,
        file_name=url.rsplit("/", 1)[-1],
        product_id=product_id,
        vehicle_id=vehicle_id,
    )
    session.add(image)
    session.flush()
    return image


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as csv_file:
        return list(csv.DictReader(csv_file))


# ------------------------------------------------------------------- items

def test_items_export_happy_path_conditions_and_archived_excluded(session, tmp_path):
    cases = [
        ("New Chair", "New", "new"),
        ("Used Chair", "Used – good", "used"),
        ("Refurb Chair", "Refurbished", "refurbished"),
        ("Mint Chair", "Like new", "used"),
    ]
    for title, condition, _expected in cases:
        product = services.create_product(
            session,
            {"title": title, "price": 200, "condition": condition,
             "brand": "OakCo", "category": "Furniture",
             "description": f"{title} description"},
        )
        add_https_image(
            session, f"https://images.example.com/{product.id}.jpg",
            product_id=product.id,
        )

    archived = services.create_product(
        session, {"title": "Old Chair", "price": 50, "status": "archived"}
    )
    add_https_image(
        session, "https://images.example.com/old.jpg", product_id=archived.id
    )

    output = tmp_path / "items-catalogue.csv"
    summary = catalogue.export_items_catalogue(session, output)
    assert summary["exported"] == 4
    assert summary["skipped"] == 0
    assert summary["errors"] == []
    assert summary["path"] == str(output)

    rows = {row["title"]: row for row in read_rows(output)}
    assert set(rows) == {title for title, _c, _e in cases}
    for title, _condition, expected in cases:
        row = rows[title]
        assert row["condition"] == expected
        assert row["price"] == "200.00 PKR"
        assert row["availability"] == "in stock"
        assert row["brand"] == "OakCo"
        assert row["google_product_category"] == "Furniture"
        assert row["description"] == f"{title} description"
        assert row["id"].startswith("LISTORA-P")
        assert row["link"] == f"https://shop.example.com/products/{row['id']}"
        assert row["image_link"].startswith("https://images.example.com/")

    activity = services.list_activity(session)
    assert activity[0].action == "catalogue_export"
    assert "items" in activity[0].detail


def test_items_skipped_without_image_or_price(session, tmp_path):
    good = services.create_product(session, {"title": "Good Chair", "price": 100})
    add_https_image(session, "https://images.example.com/good.jpg",
                    product_id=good.id)

    services.create_product(session, {"title": "No Photo Chair", "price": 100})

    no_price = services.create_product(session, {"title": "Priceless Chair"})
    add_https_image(session, "https://images.example.com/priceless.jpg",
                    product_id=no_price.id)

    free = services.create_product(session, {"title": "Free Chair", "price": 0})
    add_https_image(session, "https://images.example.com/free.jpg",
                    product_id=free.id)

    summary = catalogue.export_items_catalogue(session, tmp_path / "items.csv")
    assert summary["exported"] == 1
    assert summary["skipped"] == 3
    errors = "\n".join(summary["errors"])
    assert "No Photo Chair" in errors and "no image URL" in errors
    assert "Priceless Chair" in errors and "price" in errors
    assert "Free Chair" in errors and "price" in errors

    rows = read_rows(tmp_path / "items.csv")
    assert [row["title"] for row in rows] == ["Good Chair"]
    # Description falls back to the title when empty.
    assert rows[0]["description"] == "Good Chair"


def test_image_base_url_resolution_and_https_precedence(session, tmp_path):
    services.set_setting(
        session, "catalogue_image_base", "https://cdn.example.com/photos/"
    )

    local = services.create_product(session, {"title": "Local Chair", "price": 80})
    session.add(Image(
        file_path=str(tmp_path / "chair.jpg"), file_name="chair.jpg",
        product_id=local.id,
    ))
    session.flush()

    hosted = services.create_product(session, {"title": "Hosted Chair", "price": 90})
    session.add(Image(
        file_path=str(tmp_path / "local-first.jpg"), file_name="local-first.jpg",
        product_id=hosted.id,
    ))
    session.flush()
    add_https_image(session, "https://images.example.com/hosted.jpg",
                    product_id=hosted.id)

    summary = catalogue.export_items_catalogue(session, tmp_path / "items.csv")
    assert summary["exported"] == 2
    rows = {row["title"]: row for row in read_rows(tmp_path / "items.csv")}
    assert rows["Local Chair"]["image_link"] == (
        "https://cdn.example.com/photos/chair.jpg"
    )
    # An assigned https image wins over the image base URL.
    assert rows["Hosted Chair"]["image_link"] == (
        "https://images.example.com/hosted.jpg"
    )


def test_missing_link_base_raises(session, tmp_path):
    services.set_setting(session, "catalogue_link_base", "")
    with pytest.raises(ValueError, match="Catalogue Export page"):
        catalogue.export_items_catalogue(session, tmp_path / "items.csv")
    with pytest.raises(ValueError, match="Catalogue Export page"):
        catalogue.export_vehicles_catalogue(session, tmp_path / "vehicles.csv")


def test_currency_code_setting(session, tmp_path):
    services.set_setting(session, "currency_code", "usd")
    product = services.create_product(session, {"title": "Chair", "price": 25})
    add_https_image(session, "https://images.example.com/chair.jpg",
                    product_id=product.id)
    catalogue.export_items_catalogue(session, tmp_path / "items.csv")
    rows = read_rows(tmp_path / "items.csv")
    assert rows[0]["price"] == "25.00 USD"


# ---------------------------------------------------------------- vehicles

def test_vehicles_export_and_skips(session, tmp_path):
    bike = services.create_vehicle(
        session,
        {"vehicle_type": "Motorcycle", "year": 2016, "make": "Kawasaki",
         "model": "KX250F", "mileage": 1250, "fuel_type": "Gasoline",
         "price": 2500, "description": "Trail bike"},
    )
    add_https_image(session, "https://images.example.com/bike.jpg",
                    vehicle_id=bike.id)

    # No image -> skipped.
    services.create_vehicle(
        session, {"year": 2020, "make": "Honda", "model": "Civic", "price": 9000}
    )
    # No make/model -> skipped. (Inserted directly: create_vehicle already
    # rejects this, the export skip is a defensive second check.)
    nameless = Vehicle(year=2019, price=5000)
    session.add(nameless)
    session.flush()
    add_https_image(session, "https://images.example.com/nameless.jpg",
                    vehicle_id=nameless.id)
    # Archived -> excluded silently.
    archived = services.create_vehicle(
        session,
        {"year": 2010, "make": "Ford", "model": "Focus", "price": 3000,
         "status": "archived"},
    )
    add_https_image(session, "https://images.example.com/focus.jpg",
                    vehicle_id=archived.id)

    output = tmp_path / "vehicles-catalogue.csv"
    summary = catalogue.export_vehicles_catalogue(session, output)
    assert summary["exported"] == 1
    assert summary["skipped"] == 2
    errors = "\n".join(summary["errors"])
    assert "2020 Honda Civic" in errors and "no image URL" in errors
    assert "make and model" in errors

    rows = read_rows(output)
    assert len(rows) == 1
    row = rows[0]
    assert row["vehicle_id"] == f"LISTORA-V{bike.id}"
    assert row["title"] == "2016 Kawasaki KX250F"
    assert row["description"] == "Trail bike"
    assert row["url"] == f"https://shop.example.com/products/LISTORA-V{bike.id}"
    assert row["image[0].url"] == "https://images.example.com/bike.jpg"
    assert row["make"] == "Kawasaki"
    assert row["model"] == "KX250F"
    assert row["year"] == "2016"
    assert row["mileage.value"] == "1250"
    assert row["mileage.unit"] == "KM"
    assert row["price"] == "2500.00 PKR"
    assert row["availability"] == "available"

    activity = services.list_activity(session)
    assert activity[0].action == "catalogue_export"
    assert "vehicles" in activity[0].detail
