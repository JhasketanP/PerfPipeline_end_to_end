"""Synthetic test data shared by the API and JMeter CSV fixtures."""
import csv
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "test-data"

def read_csv(name):
    with (DATA / name).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))

USERS = {row["username"]: row["password"] for row in read_csv("users.csv")}
PRODUCTS = [
    {"id": row["product_id"], "name": row["name"], "price": int(row["price"])}
    for row in read_csv("products.csv")
]
PRODUCT_BY_ID = {product["id"]: product for product in PRODUCTS}
