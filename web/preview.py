import mimetypes
import os
import random
import sys
import time
import types
import uuid
from datetime import date
from html import escape

os.environ.setdefault("STORAGE_CONNECTION", "preview")
os.environ.setdefault("FUNCTION_URL", "http://preview.invalid/process")

DELAY = float(os.environ.get("PREVIEW_DELAY", "5"))

SAMPLES = [
    ("2026-11-10", "Marjane Hay Riad", "Groceries", 412.30, "Buy staples in bulk once a month instead of weekly top-ups."),
    ("2026-11-08", "Paul Agdal", "Food", 96.00, "Brew coffee at home on weekdays to save about 400 MAD a month."),
    ("2026-11-06", "ONCF Al Boraq", "Transport", 224.00, "Book Al Boraq tickets a week ahead for the cheapest fares."),
    ("2026-11-03", "Pharmacie Agdal", "Health", 148.50, "Ask for the generic version of the same medicine."),
    ("2026-11-01", "Megarama Rabat", "Entertainment", 130.00, "Go on weekday mornings when tickets are discounted."),
    ("2026-10-28", "Carrefour Market", "Groceries", 356.80, "Write a list before you shop and stick to it."),
    ("2026-10-24", "Zara Arribat Center", "Shopping", 799.00, "Wait for the seasonal sales before buying clothes."),
    ("2026-10-19", "Glovo", "Food", 84.00, "Pick up the order yourself to skip the delivery fee."),
    ("2026-10-15", "Afriquia", "Transport", 300.00, "Keep tyres inflated to use less fuel."),
    ("2026-10-09", "BIM", "Groceries", 127.40, "Store brands are often half the price of the big names."),
    ("2026-10-02", "Decathlon Sale", "Shopping", 449.00, "Compare prices online before buying sports gear."),
    ("2026-09-27", "La Sqala", "Food", 285.00, "Share starters and skip bottled water to trim the bill."),
    ("2026-09-21", "Tramway Rabat-Sale", "Transport", 60.00, "A monthly pass is cheaper after about twenty rides."),
    ("2026-09-14", "Aswak Assalam", "Groceries", 508.90, "Check the weekly flyer and plan meals around the offers."),
    ("2026-09-05", "Librairie Kalila Wa Dimna", "Other", 215.00, "Borrow from the university library before buying books."),
    ("2026-08-30", "Jumia", "Shopping", 329.00, "Leave items in the cart a day before paying."),
    ("2026-08-18", "inDrive", "Transport", 45.00, "Share the ride with classmates going the same way."),
    ("2026-08-11", "Label'Vie", "Groceries", 263.70, "Buy fruit and vegetables at the souk instead."),
    ("2026-08-02", "Cafe Carrion", "Food", 58.00, "Set a weekly budget for eating out."),
    ("2026-07-22", "Clinique Agdal", "Health", 400.00, "Send the receipt to your insurance for a refund."),
    ("2026-07-09", "McDonald's Agdal", "Food", 72.00, "Use the app offers when ordering."),
    ("", "Hanout El Baraka", "Other", 35.00, "Small daily purchases add up, track them too."),
]

ITEMS = {
    "Food": ["Menu", "Boisson", "Dessert"],
    "Groceries": ["Lait 1L", "Pain complet", "Huile olive", "Oeufs x12", "Tomates"],
    "Transport": ["Billet"],
    "Shopping": ["Article", "Article"],
    "Health": ["Ordonnance"],
    "Entertainment": ["Entree x2"],
    "Other": ["Divers"],
}

entities = []
uploads = {}

for when, merchant, category, total, tip in SAMPLES:
    entities.append(
        {
            "PartitionKey": "receipts",
            "RowKey": str(uuid.uuid4()),
            "blob": f"{uuid.uuid4()}.svg",
            "merchant": merchant,
            "date": when,
            "total": total,
            "currency": "MAD",
            "category": category,
            "tip": tip,
        }
    )


class FakeTable:
    def list_entities(self):
        return [dict(entity) for entity in entities]


class FakeTableService:
    @classmethod
    def from_connection_string(cls, connection):
        return cls()

    def get_table_client(self, name):
        return FakeTable()


class FakeBlob:
    def __init__(self, name):
        self.name = name
        self.url = f"/preview-blob/{name}"

    def upload_blob(self, data):
        uploads[self.name] = data


class FakeBlobService:
    account_name = "preview"
    credential = types.SimpleNamespace(account_key="preview")

    @classmethod
    def from_connection_string(cls, connection):
        return cls()

    def get_blob_client(self, container, name):
        return FakeBlob(name)


class FakeSasPermissions:
    def __init__(self, **options):
        self.options = options


class FakeResponse:
    def __init__(self, payload):
        self.status_code = 200
        self.payload = payload

    def json(self):
        return self.payload


def fake_sas(**options):
    return "sig=preview"


def fake_post(url, json=None, timeout=None):
    time.sleep(DELAY)
    _, merchant, category, _, tip = random.choice(SAMPLES)
    expense = {
        "PartitionKey": "receipts",
        "RowKey": str(uuid.uuid4()),
        "blob": json["name"],
        "merchant": merchant,
        "date": date.today().isoformat(),
        "total": round(random.uniform(40, 600), 2),
        "currency": "MAD",
        "category": category,
        "tip": tip,
    }
    entities.append(expense)
    return FakeResponse(expense)


def module(name, **members):
    fake = types.ModuleType(name)
    for key, value in members.items():
        setattr(fake, key, value)
    sys.modules[name] = fake
    return fake


module("azure")
module("azure.data")
module("azure.data.tables", TableServiceClient=FakeTableService)
module("azure.storage")
module(
    "azure.storage.blob",
    BlobSasPermissions=FakeSasPermissions,
    BlobServiceClient=FakeBlobService,
    generate_blob_sas=fake_sas,
)
module("requests", post=fake_post)

import app as tracker


def drawn_receipt(entity):
    rows = ITEMS.get(entity["category"], ITEMS["Other"])
    share = entity["total"] / len(rows)
    lines = "".join(
        f'<text x="30" y="{200 + i * 34}">{escape(item)}</text>'
        f'<text x="330" y="{200 + i * 34}" text-anchor="end">{share:.2f}</text>'
        for i, item in enumerate(rows)
    )
    foot = 200 + len(rows) * 34 + 40
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 560" font-family="Helvetica, Arial, sans-serif" '
        'font-size="17" fill="#1b1b1b">'
        '<rect width="360" height="560" fill="#d9d4c8"/>'
        '<rect x="14" y="20" width="332" height="520" fill="#fdfdfb"/>'
        f'<text x="180" y="84" text-anchor="middle" font-size="24" font-weight="700">{escape(entity["merchant"])}</text>'
        f'<text x="180" y="116" text-anchor="middle">{escape(entity["date"] or "date illisible")}</text>'
        '<text x="180" y="146" text-anchor="middle" fill="#777">Sample receipt for the preview</text>'
        f"{lines}"
        f'<text x="30" y="{foot}" font-size="22" font-weight="700">TOTAL</text>'
        f'<text x="330" y="{foot}" text-anchor="end" font-size="22" font-weight="700">'
        f'{entity["total"]:.2f} {escape(entity["currency"])}</text>'
        f'<text x="180" y="{foot + 60}" text-anchor="middle" fill="#777">Merci de votre visite</text>'
        "</svg>"
    )


@tracker.app.route("/preview-blob/<name>")
def preview_blob(name):
    if name in uploads:
        kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
        return tracker.app.response_class(uploads[name], mimetype=kind)
    for entity in entities:
        if entity["blob"] == name:
            return tracker.app.response_class(drawn_receipt(entity), mimetype="image/svg+xml")
    return "Not found", 404


if __name__ == "__main__":
    tracker.app.config["TEMPLATES_AUTO_RELOAD"] = True
    tracker.app.run(host="127.0.0.1", port=int(os.environ.get("PREVIEW_PORT", "5055")), threaded=True)
