import base64
import json
import logging
import os
import time
import uuid

import azure.functions as func
import requests
from azure.core.exceptions import ResourceNotFoundError
from azure.data.tables import TableServiceClient
from azure.storage.blob import BlobServiceClient

CATEGORIES = ["Food", "Groceries", "Transport", "Shopping", "Health", "Entertainment", "Other"]


def read_receipt(image_bytes):
    endpoint = os.environ["DOC_ENDPOINT"].rstrip("/")
    key = os.environ["DOC_KEY"]
    url = f"{endpoint}/documentintelligence/documentModels/prebuilt-receipt:analyze?api-version=2024-11-30"
    body = {"base64Source": base64.b64encode(image_bytes).decode()}
    response = requests.post(url, headers={"Ocp-Apim-Subscription-Key": key}, json=body)
    response.raise_for_status()
    result_url = response.headers["Operation-Location"]
    for _ in range(30):
        time.sleep(1)
        result = requests.get(result_url, headers={"Ocp-Apim-Subscription-Key": key}).json()
        if result["status"] == "succeeded":
            documents = result["analyzeResult"].get("documents", [])
            fields = documents[0]["fields"] if documents else {}
            return fields, result["analyzeResult"].get("content", "")
        if result["status"] == "failed":
            raise Exception("Document Intelligence could not read the receipt")
    raise Exception("Document Intelligence took too long")


def extract(fields):
    merchant = fields.get("MerchantName", {})
    total = fields.get("Total", {}).get("valueCurrency", {})
    items = []
    for item in fields.get("Items", {}).get("valueArray", []):
        description = item.get("valueObject", {}).get("Description", {})
        items.append(description.get("valueString") or description.get("content", ""))
    return {
        "merchant": merchant.get("valueString") or merchant.get("content") or "Unknown",
        "date": fields.get("TransactionDate", {}).get("valueDate", ""),
        "total": float(total.get("amount", 0)),
        "currency": total.get("currencyCode", "MAD"),
        "items": [i for i in items if i],
    }


def categorize(receipt, text):
    url = os.environ["LLM_ENDPOINT"].rstrip("/") + "/openai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {os.environ['LLM_KEY']}"}
    prompt = (
        f"Receipt text:\n{text[:1500]}\n\n"
        f"Detected store: {receipt['merchant']}, detected date: {receipt['date'] or 'none'}, "
        f"total: {receipt['total']}. Choose one category from {CATEGORIES} and give a short "
        "money-saving tip (max 15 words). Also give the store name and the purchase date (YYYY-MM-DD) "
        'from the text, or "" if not found. Answer only in JSON: '
        '{"category": "...", "tip": "...", "merchant": "...", "date": "..."}'
    )
    body = {
        "model": os.environ.get("LLM_MODEL", "gpt-4o"),
        "max_tokens": 150,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": prompt}],
    }
    response = requests.post(url, headers=headers, json=body)
    response.raise_for_status()
    answer = json.loads(response.json()["choices"][0]["message"]["content"])
    category = answer.get("category") if answer.get("category") in CATEGORIES else "Other"
    if receipt["merchant"] == "Unknown" and answer.get("merchant"):
        receipt["merchant"] = answer["merchant"]
    if not receipt["date"] and len(answer.get("date", "")) == 10:
        receipt["date"] = answer["date"]
    return category, answer.get("tip", "")


def main(req: func.HttpRequest) -> func.HttpResponse:
    try:
        name = req.get_json()["name"]
    except (ValueError, KeyError):
        return func.HttpResponse("Send a JSON body like {\"name\": \"photo.jpg\"}", status_code=400)

    connection = os.environ["STORAGE_CONNECTION"]
    blob = BlobServiceClient.from_connection_string(connection).get_blob_client("receipts", name)
    try:
        image = blob.download_blob().readall()
    except ResourceNotFoundError:
        return func.HttpResponse(f"No blob named {name} in receipts", status_code=404)

    fields, text = read_receipt(image)
    receipt = extract(fields)
    category, tip = categorize(receipt, text)

    expense = {
        "PartitionKey": "receipts",
        "RowKey": str(uuid.uuid4()),
        "blob": name,
        "merchant": receipt["merchant"],
        "date": receipt["date"],
        "total": receipt["total"],
        "currency": receipt["currency"],
        "category": category,
        "tip": tip,
    }
    table = TableServiceClient.from_connection_string(connection).get_table_client("expenses")
    table.create_entity(expense)
    logging.info(f"Processed {name}: {receipt['merchant']} {receipt['total']} {category}")
    return func.HttpResponse(json.dumps(expense), mimetype="application/json")
