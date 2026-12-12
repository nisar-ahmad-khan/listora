"""Backend tests: database + services, against a temporary data directory.

These tests never import desktop_app or the legacy helpers.
"""

import csv

import pytest

from marketplace_manager import services
from marketplace_manager.database import get_engine, get_session_factory, init_db

ITEM_HEADERS = [
    "Title", "Photos Folder", "Photos Names", "Price", "Category",
    "Condition", "Brand", "Description", "Location", "Groups",
]
VEHICLE_HEADERS = [
    "Photos Folder", "Photos Names", "Vehicle Type", "Year", "Make",
    "Model", "Mileage", "Fuel Type", "Price", "Description", "Location",
    "Groups",
]


@pytest.fixture()
def session(tmp_path):
    engine = get_engine(tmp_path / "data")
    init_db(engine)
    factory = get_session_factory(engine)
    with factory() as db_session:
        yield db_session
        db_session.commit()


def write_csv(path, headers, rows):
    with path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)
    return path


# ---------------------------------------------------------------- products

def test_product_crud_and_search(session):
    product = services.create_product(
        session,
        {"title": "Wooden Chair", "price": "49.99", "brand": "OakCo",
         "category": "Furniture", "description": "Sturdy dining chair"},
        group_names=["Local Sales", "Furniture Finds"],
    )
    assert product.id is not None
    assert product.status == "draft"
    assert product.price == pytest.approx(49.99)
    assert {group.name for group in product.groups} == {"Local Sales", "Furniture Finds"}

    services.create_product(session, {"title": "Desk Lamp", "price": 15})

    assert [p.title for p in services.list_products(session)] == [
        "Desk Lamp", "Wooden Chair",
    ]
    assert [p.title for p in services.list_products(session, search="oakco")] == [
        "Wooden Chair"
    ]
    assert [p.title for p in services.list_products(session, search="DINING")] == [
        "Wooden Chair"
    ]
    assert services.list_products(session, status="ready") == []

    updated = services.update_product(
        session, product.id, {"price": 39.5, "status": "ready"},
        group_names=["Local Sales"],
    )
    assert updated.price == pytest.approx(39.5)
    assert updated.status == "ready"
    assert [group.name for group in updated.groups] == ["Local Sales"]
    assert services.get_product(session, product.id).title == "Wooden Chair"

    services.delete_product(session, product.id)
    assert services.get_product(session, product.id) is None
    assert [p.title for p in services.list_products(session)] == ["Desk Lamp"]


def test_product_validation_errors(session):
    with pytest.raises(ValueError, match="title is required"):
        services.create_product(session, {"title": "  "})
    with pytest.raises(ValueError, match="Price must be a number"):
        services.create_product(session, {"title": "Chair", "price": "free"})
    with pytest.raises(ValueError, match="cannot be negative"):
        services.create_product(session, {"title": "Chair", "price": -1})
    with pytest.raises(ValueError, match="Status must be one of"):
        services.create_product(session, {"title": "Chair", "status": "live"})


def test_activity_logged_on_product_creation(session):
    services.create_product(session, {"title": "Bookshelf", "price": 80})
    activity = services.list_activity(session)
    assert activity
    assert activity[0].action == "product_created"
    assert "Bookshelf" in activity[0].detail


# ---------------------------------------------------------------- vehicles

def test_vehicle_crud_and_validation(session):
    vehicle = services.create_vehicle(
        session,
        {"vehicle_type": "Motorcycle", "year": "2016", "make": "Kawasaki",
         "model": "KX250F", "mileage": "1,250", "fuel_type": "Gasoline",
         "price": "2500"},
        group_names=["Bike Sales"],
    )
    assert vehicle.display_title == "2016 Kawasaki KX250F"
    assert vehicle.mileage == 1250

    assert [v.id for v in services.list_vehicles(session, search="kawasaki")] == [
        vehicle.id
    ]
    assert services.list_vehicles(session, search="honda") == []

    updated = services.update_vehicle(session, vehicle.id, {"price": 2300})
    assert updated.price == pytest.approx(2300)

    with pytest.raises(ValueError, match="between 1900 and 2100"):
        services.create_vehicle(session, {"make": "Ford", "year": 1800})
    with pytest.raises(ValueError, match="Mileage cannot be negative"):
        services.create_vehicle(session, {"make": "Ford", "mileage": -5})
    with pytest.raises(ValueError, match="whole number"):
        services.create_vehicle(session, {"make": "Ford", "year": "unknown"})

    services.delete_vehicle(session, vehicle.id)
    assert services.get_vehicle(session, vehicle.id) is None


# ------------------------------------------------------------------ groups

def test_group_get_or_create_via_product_creation(session):
    services.create_product(
        session, {"title": "Sofa", "price": 100}, group_names=["Local Sales"]
    )
    services.create_product(
        session, {"title": "Table", "price": 60}, group_names=["local sales"]
    )
    groups = services.list_groups(session)
    assert len(groups) == 1
    assert groups[0].name == "Local Sales"
    assert groups[0].product_count == 2
    assert groups[0].vehicle_count == 0

    with pytest.raises(ValueError, match="already exists"):
        services.create_group(session, "LOCAL SALES")

    services.delete_group(session, groups[0].id)
    assert services.list_groups(session) == []
    # Products survive group deletion.
    assert len(services.list_products(session)) == 2


# ------------------------------------------------------------------ import

def test_import_items_csv_skips_invalid_rows_and_creates_groups(session, tmp_path):
    path = write_csv(
        tmp_path / "items.csv",
        ITEM_HEADERS,
        [
            {"Title": "Chair", "Photos Folder": "C:\\Pictures",
             "Photos Names": "a.jpg; b.jpg", "Price": "25",
             "Category": "Furniture", "Condition": "Used – good",
             "Brand": "OakCo", "Description": "Nice chair",
             "Location": "London", "Groups": "Local Sales; Furniture Finds"},
            {"Title": "", "Photos Folder": "", "Photos Names": "",
             "Price": "10", "Category": "", "Condition": "", "Brand": "",
             "Description": "No title", "Location": "", "Groups": ""},
            {"Title": "Lamp", "Photos Folder": "", "Photos Names": "",
             "Price": "not-a-price", "Category": "", "Condition": "",
             "Brand": "", "Description": "", "Location": "", "Groups": ""},
        ],
    )
    batch = services.import_items_csv(session, path)
    assert batch.kind == "items"
    assert batch.rows_total == 3
    assert batch.rows_imported == 1
    assert batch.rows_skipped == 2
    assert "Row 3" in batch.errors
    assert "Row 4" in batch.errors

    products = services.list_products(session)
    assert [p.title for p in products] == ["Chair"]
    assert {g.name for g in products[0].groups} == {"Local Sales", "Furniture Finds"}
    assert {g.name for g in services.list_groups(session)} == {
        "Local Sales", "Furniture Finds",
    }


def test_import_vehicles_csv(session, tmp_path):
    path = write_csv(
        tmp_path / "vehicles.csv",
        VEHICLE_HEADERS,
        [
            {"Photos Folder": "C:\\Pictures", "Photos Names": "bike.jpg",
             "Vehicle Type": "Motorcycle", "Year": "2016",
             "Make": "Kawasaki", "Model": "KX250F", "Mileage": "1250",
             "Fuel Type": "Gasoline", "Price": "2500",
             "Description": "Trail bike", "Location": "London",
             "Groups": "Bike Sales"},
            {"Photos Folder": "", "Photos Names": "", "Vehicle Type": "Car",
             "Year": "twenty", "Make": "Ford", "Model": "Focus",
             "Mileage": "90000", "Fuel Type": "Petrol", "Price": "3000",
             "Description": "", "Location": "", "Groups": ""},
        ],
    )
    batch = services.import_vehicles_csv(session, path)
    assert batch.rows_total == 2
    assert batch.rows_imported == 1
    assert batch.rows_skipped == 1
    assert "Year" in batch.errors

    vehicles = services.list_vehicles(session)
    assert len(vehicles) == 1
    assert vehicles[0].make == "Kawasaki"
    assert vehicles[0].model == "KX250F"
    assert vehicles[0].mileage == 1250
    assert vehicles[0].price == pytest.approx(2500)
    assert [g.name for g in vehicles[0].groups] == ["Bike Sales"]


def test_import_missing_headers_raises(session, tmp_path):
    path = write_csv(tmp_path / "bad.csv", ["Title", "Price"],
                     [{"Title": "Chair", "Price": "10"}])
    with pytest.raises(ValueError, match="missing required column"):
        services.import_items_csv(session, path)


# ------------------------------------------------------------------ images

def test_image_registration_validation_and_assignment(session, tmp_path):
    product = services.create_product(session, {"title": "Chair", "price": 25})

    with pytest.raises(ValueError, match="Unsupported image type"):
        services.register_image(session, tmp_path / "notes.txt")
    with pytest.raises(ValueError, match="not found"):
        services.register_image(session, tmp_path / "missing.jpg")

    photo = tmp_path / "chair.jpg"
    photo.write_bytes(b"\xff\xd8\xff fake jpeg bytes")
    image = services.register_image(session, photo)
    assert image.file_name == "chair.jpg"
    assert image.size_bytes == photo.stat().st_size
    assert image.exists is True
    assert image.product_id is None

    with pytest.raises(ValueError, match="already in the library"):
        services.register_image(session, photo)

    assigned = services.assign_image(session, image.id, product_id=product.id)
    assert assigned.product_id == product.id
    assert [img.id for img in services.list_images(session)] == [image.id]

    services.delete_image(session, image.id)
    assert services.list_images(session) == []
    assert photo.exists()  # record removal never deletes the file


# ------------------------------------------------------------------- queue

def test_queue_lifecycle(session):
    product = services.create_product(session, {"title": "Chair", "price": 25})
    vehicle = services.create_vehicle(
        session, {"make": "Kawasaki", "model": "KX250F", "price": 2500}
    )

    job = services.add_to_queue(session, product_id=product.id, note="Post Friday")
    assert job.status == "pending"
    assert job.title == "Chair"

    vehicle_job = services.add_to_queue(session, vehicle_id=vehicle.id)
    assert vehicle_job.title == "Kawasaki KX250F"

    with pytest.raises(ValueError, match="exactly one"):
        services.add_to_queue(session)
    with pytest.raises(ValueError, match="exactly one"):
        services.add_to_queue(session, product_id=product.id, vehicle_id=vehicle.id)

    completed = services.complete_job(session, job.id)
    assert completed.status == "completed"
    assert completed.completed_at is not None
    with pytest.raises(ValueError, match="already completed"):
        services.complete_job(session, job.id)

    cancelled = services.cancel_job(session, vehicle_job.id)
    assert cancelled.status == "cancelled"

    assert services.list_queue(session, status="pending") == []
    assert len(services.list_queue(session)) == 2


# ------------------------------------------------------- settings / stats

def test_settings_round_trip(session):
    assert services.get_setting(session, "currency_symbol", "$") == "$"
    services.set_setting(session, "currency_symbol", "£")
    assert services.get_setting(session, "currency_symbol") == "£"
    services.set_setting(session, "currency_symbol", "Rs ")
    assert services.get_setting(session, "currency_symbol") == "Rs"


def test_account_labels(session):
    account = services.create_account_label(session, "Main account", note="Personal")
    assert [a.label for a in services.list_account_labels(session)] == ["Main account"]
    with pytest.raises(ValueError, match="already exists"):
        services.create_account_label(session, "main account")
    services.delete_account_label(session, account.id)
    assert services.list_account_labels(session) == []


def test_dashboard_stats(session):
    product = services.create_product(session, {"title": "Chair", "price": 25},
                                      group_names=["Local Sales"])
    services.create_vehicle(session, {"make": "Ford", "model": "Focus", "price": 3000})
    services.add_to_queue(session, product_id=product.id)

    stats = services.dashboard_stats(session)
    assert stats["products"] == 1
    assert stats["vehicles"] == 1
    assert stats["groups"] == 1
    assert stats["images"] == 0
    assert stats["queue_pending"] == 1
    assert stats["recent_activity"]
    assert stats["recent_activity"][0].action == "queue_added"
