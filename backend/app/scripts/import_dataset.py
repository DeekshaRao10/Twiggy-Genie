import csv
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = PROJECT_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select

from app.db.database import SessionLocal
from app.db.commerce_models import Dish, Restaurant


RESTAURANT_COLUMNS = {
    "id",
    "name",
    "city",
    "cuisine",
    "description",
    "lat",
    "lng",
    "rating",
    "open_hours",
    "is_open",
    "price_band",
}

DISH_COLUMNS = {
    "id",
    "restaurant_id",
    "name",
    "veg_type",
    "jain_friendly",
    "spice_level",
    "allergens",
    "price",
    "prep_minutes",
    "rating",
}


class DatasetValidationError(ValueError):
    pass


def parse_bool(value, field_name, record_id):
    if isinstance(value, bool):
        return value

    normalized = str(value).strip().lower()
    if normalized in {"true", "1", "yes"}:
        return True
    if normalized in {"false", "0", "no"}:
        return False

    raise DatasetValidationError(
        f"{record_id}: invalid boolean for {field_name}: {value!r}"
    )


def parse_int(value, field_name, record_id):
    try:
        return int(value)
    except (TypeError, ValueError) as error:
        raise DatasetValidationError(
            f"{record_id}: invalid integer for {field_name}: {value!r}"
        ) from error


def parse_float(value, field_name, record_id):
    try:
        return float(value)
    except (TypeError, ValueError) as error:
        raise DatasetValidationError(
            f"{record_id}: invalid number for {field_name}: {value!r}"
        ) from error


def parse_allergens(value, record_id):
    if value is None:
        return []

    if isinstance(value, list):
        items = value
    else:
        items = str(value).split(";")

    return [
        str(item).strip().lower()
        for item in items
        if str(item).strip()
    ]


def read_csv(path, required_columns):
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise DatasetValidationError(
                f"{path.relative_to(PROJECT_ROOT)}: missing CSV header"
            )

        missing = required_columns - set(reader.fieldnames)
        if missing:
            raise DatasetValidationError(
                f"{path.relative_to(PROJECT_ROOT)}: missing columns "
                f"{sorted(missing)}"
            )

        return list(reader)


def read_json(path):
    with path.open("r", encoding="utf-8-sig") as handle:
        data = json.load(handle)

    if not isinstance(data, list):
        raise DatasetValidationError(
            f"{path.relative_to(PROJECT_ROOT)}: JSON root must be a list"
        )

    return data


def validate_restaurants(rows):
    if len(rows) != 120:
        raise DatasetValidationError(
            f"restaurants.csv: expected 120 records, found {len(rows)}"
        )

    seen = set()
    for row in rows:
        record_id = str(row.get("id", "")).strip()
        if not record_id:
            raise DatasetValidationError("restaurant: missing id")
        if record_id in seen:
            raise DatasetValidationError(
                f"restaurant {record_id}: duplicate ID in CSV"
            )
        seen.add(record_id)

        if not (record_id.startswith("R") and record_id[1:].isdigit()):
            raise DatasetValidationError(
                f"restaurant {record_id}: invalid dataset ID format"
            )

        for field in ("name", "city", "cuisine", "open_hours"):
            if not str(row.get(field, "")).strip():
                raise DatasetValidationError(
                    f"restaurant {record_id}: missing {field}"
                )

        parse_float(row.get("lat"), "lat", record_id)
        parse_float(row.get("lng"), "lng", record_id)
        parse_float(row.get("rating"), "rating", record_id)
        parse_int(row.get("price_band"), "price_band", record_id)
        parse_bool(row.get("is_open"), "is_open", record_id)

    expected = {f"R{number:03d}" for number in range(1, 121)}
    if seen != expected:
        raise DatasetValidationError(
            "restaurants.csv: IDs must be exactly R001 through R120"
        )

    return rows


def validate_dishes(rows, restaurant_ids):
    if len(rows) != 3000:
        raise DatasetValidationError(
            f"dishes.csv: expected 3000 records, found {len(rows)}"
        )

    seen = set()
    for row in rows:
        record_id = str(row.get("id", "")).strip()
        if not record_id:
            raise DatasetValidationError("dish: missing id")
        if record_id in seen:
            raise DatasetValidationError(
                f"dish {record_id}: duplicate ID in CSV"
            )
        seen.add(record_id)

        if not (record_id.startswith("D") and record_id[1:].isdigit()):
            raise DatasetValidationError(
                f"dish {record_id}: invalid dataset ID format"
            )

        restaurant_id = str(row.get("restaurant_id", "")).strip()
        if restaurant_id not in restaurant_ids:
            raise DatasetValidationError(
                f"dish {record_id}: unknown restaurant_id {restaurant_id}"
            )

        if not str(row.get("name", "")).strip():
            raise DatasetValidationError(
                f"dish {record_id}: missing name"
            )

        veg_type = str(row.get("veg_type", "")).strip().lower()
        if veg_type not in {"veg", "egg", "nonveg"}:
            raise DatasetValidationError(
                f"dish {record_id}: invalid veg_type {veg_type!r}"
            )

        parse_bool(row.get("jain_friendly"), "jain_friendly", record_id)
        parse_int(row.get("spice_level"), "spice_level", record_id)
        parse_int(row.get("price"), "price", record_id)
        parse_int(row.get("prep_minutes"), "prep_minutes", record_id)
        parse_float(row.get("rating"), "rating", record_id)

    expected = {f"D{number:04d}" for number in range(1, 3001)}
    if seen != expected:
        raise DatasetValidationError(
            "dishes.csv: IDs must be exactly D0001 through D3000"
        )

    return rows


def validate_json_consistency(csv_restaurants, csv_dishes):
    json_restaurants = read_json(PROJECT_ROOT / "data" / "restaurants.json")
    json_dishes = read_json(PROJECT_ROOT / "data" / "dishes.json")

    csv_restaurant_ids = {row["id"] for row in csv_restaurants}
    json_restaurant_ids = {row["id"] for row in json_restaurants}
    if csv_restaurant_ids != json_restaurant_ids:
        raise DatasetValidationError(
            "restaurants.csv and restaurants.json have different IDs"
        )

    csv_dish_ids = {row["id"] for row in csv_dishes}
    json_dish_ids = {row["id"] for row in json_dishes}
    if csv_dish_ids != json_dish_ids:
        raise DatasetValidationError(
            "dishes.csv and dishes.json have different IDs"
        )


def import_dataset():
    restaurants_csv = PROJECT_ROOT / "data" / "restaurants.csv"
    dishes_csv = PROJECT_ROOT / "data" / "dishes.csv"

    restaurant_rows = read_csv(restaurants_csv, RESTAURANT_COLUMNS)
    dish_rows = read_csv(dishes_csv, DISH_COLUMNS)

    restaurant_rows = validate_restaurants(restaurant_rows)
    restaurant_ids = {row["id"] for row in restaurant_rows}
    dish_rows = validate_dishes(dish_rows, restaurant_ids)
    validate_json_consistency(restaurant_rows, dish_rows)

    db = SessionLocal()
    try:
        for row in restaurant_rows:
            record_id = str(row["id"]).strip()
            restaurant = db.get(Restaurant, record_id)
            if restaurant is None:
                restaurant = Restaurant(id=record_id)

            restaurant.name = str(row["name"]).strip()
            restaurant.city = str(row["city"]).strip()
            restaurant.cuisine = str(row["cuisine"]).strip()
            restaurant.description = (
                str(row["description"]).strip()
                if row.get("description")
                else None
            )
            restaurant.latitude = parse_float(row["lat"], "lat", record_id)
            restaurant.longitude = parse_float(row["lng"], "lng", record_id)
            restaurant.rating = parse_float(row["rating"], "rating", record_id)
            restaurant.open_hours = str(row["open_hours"]).strip()
            restaurant.is_open = parse_bool(
                row["is_open"], "is_open", record_id
            )
            restaurant.price_band = parse_int(
                row["price_band"], "price_band", record_id
            )
            db.merge(restaurant)

        for row in dish_rows:
            record_id = str(row["id"]).strip()
            dish = db.get(Dish, record_id)
            if dish is None:
                dish = Dish(id=record_id)

            dish.restaurant_id = str(row["restaurant_id"]).strip()
            dish.name = str(row["name"]).strip()
            dish.veg_type = str(row["veg_type"]).strip().lower()
            dish.jain_friendly = parse_bool(
                row["jain_friendly"], "jain_friendly", record_id
            )
            dish.spice_level = parse_int(
                row["spice_level"], "spice_level", record_id
            )
            dish.allergens = parse_allergens(
                row["allergens"], record_id
            )
            dish.price = parse_int(row["price"], "price", record_id)
            dish.prep_minutes = parse_int(
                row["prep_minutes"], "prep_minutes", record_id
            )
            dish.rating = parse_float(row["rating"], "rating", record_id)
            db.merge(dish)

        db.commit()
        print(
            "Dataset import complete: "
            f"{len(restaurant_rows)} restaurants, "
            f"{len(dish_rows)} dishes."
        )

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    try:
        import_dataset()
    except DatasetValidationError as error:
        print(f"Validation error: {error}", file=sys.stderr)
        raise SystemExit(2)
    except Exception as error:
        print(f"Import failed: {error}", file=sys.stderr)
        raise SystemExit(1)
