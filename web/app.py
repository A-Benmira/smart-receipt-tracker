import os
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import requests
from azure.data.tables import TableServiceClient
from azure.storage.blob import BlobSasPermissions, BlobServiceClient, generate_blob_sas
from flask import Flask, redirect, render_template, request

app = Flask(__name__)
connection = os.environ["STORAGE_CONNECTION"]
blob_service = BlobServiceClient.from_connection_string(connection)
table = TableServiceClient.from_connection_string(connection).get_table_client("expenses")
RATES = {"MAD": 1.0, "EUR": 10.8, "USD": 9.3, "AED": 2.5}


def to_mad(e):
    return round(e["total"] * RATES.get(e.get("currency", "MAD"), 1.0), 2)


def sas_url(name):
    blob = blob_service.get_blob_client("receipts", name)
    token = generate_blob_sas(
        account_name=blob_service.account_name,
        container_name="receipts",
        blob_name=name,
        account_key=blob_service.credential.account_key,
        permission=BlobSasPermissions(read=True),
        expiry=datetime.now(timezone.utc) + timedelta(minutes=15),
    )
    return f"{blob.url}?{token}"


@app.route("/")
def index():
    expenses = sorted(table.list_entities(), key=lambda e: e.get("date", ""), reverse=True)
    by_category = defaultdict(float)
    by_month = defaultdict(float)
    for e in expenses:
        e["total_mad"] = to_mad(e)
        by_category[e["category"]] += e["total_mad"]
        by_month[e["date"][:7] or "No date"] += e["total_mad"]
        e["image"] = sas_url(e["blob"])
    grand_total = sum(by_category.values())
    return render_template(
        "index.html",
        expenses=expenses,
        by_category=sorted(by_category.items(), key=lambda x: -x[1]),
        by_month=sorted(by_month.items(), reverse=True),
        grand_total=grand_total,
        tip=expenses[0]["tip"] if expenses else "",
        message=request.args.get("message"),
    )


@app.route("/upload", methods=["POST"])
def upload():
    file = request.files.get("receipt")
    if not file or not file.filename:
        return redirect("/?message=Choose a photo first")
    name = f"{uuid.uuid4()}{os.path.splitext(file.filename)[1].lower()}"
    blob_service.get_blob_client("receipts", name).upload_blob(file.read())
    response = requests.post(os.environ["FUNCTION_URL"], json={"name": name}, timeout=90)
    if response.status_code != 200:
        return redirect(f"/?message=Processing failed ({response.status_code})")
    expense = response.json()
    return redirect(f"/?message=Added {expense['merchant']}: {expense['total']} {expense['currency']} ({expense['category']})")
