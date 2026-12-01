# Smart Receipt Tracker

Snap a receipt. Five Azure services read it, sort it and add it to your spending dashboard, with no typing.

Cloud Foundations project, Université Internationale de Rabat (UIR), 2026. Built by Abderrahmane Benmira and Adam Zaida.

![Dashboard](docs/dashboard.jpg)

## How it works

![Architecture](docs/architecture.png)

1. The user uploads a photo on the website (Azure Container Apps).
2. The website saves it in a private Blob container under a unique name.
3. The website calls the Azure Function over HTTP with the blob name and the function key.
4. The Function sends the photo to Azure AI Document Intelligence, which reads the store, date, items and total.
5. The Function sends the receipt text to gpt-4.1-mini (Microsoft Foundry), which returns a category, a saving tip, and the store or date when they are missing.
6. The Function saves one row in Table Storage.
7. The website reads the rows and shows the photos through read-only SAS links valid 15 minutes.

A full upload takes about 5 seconds.

## Azure services

| Service | Role |
| --- | --- |
| Azure Storage (Blob + Table) | Receipt photos and one row per expense |
| Azure AI Document Intelligence | `prebuilt-receipt` model, free F0 tier |
| Microsoft Foundry | `gpt-4.1-mini` for the category and the tip, JSON output |
| Azure Functions | `ProcessReceipt`, HTTP trigger, Python 3.12, Flex Consumption |
| Azure Container Apps | Flask website in a Docker image, HTTPS, scales from 0 to 5 replicas |

## Features

- Spending per category and per month, with the latest AI tip
- EUR, USD and AED receipts converted to MAD with fixed rates
- Live upload progress in four steps
- Works on phone and desktop

![Upload](docs/upload.jpg)

## Security

- Private Blob container, photos only shown through read-only SAS links that expire after 15 minutes
- Function protected by its key (401 without it), called only from the server, never from the browser
- No key in the code or the Docker image: Function App environment variables and Container App secrets
- Private Docker Hub repository pulled with an access token

## Scaling and monitoring

The Container App scales to zero when idle and added a second replica under a load test of 400 requests (`burst.py`).

![Replica count](docs/replicas.jpg)

Application Insights tracks every run of the Function (average 4.73 s, mostly Document Intelligence).

![Live metrics](docs/live-metrics.jpg)

## Project structure

```
function/
  ProcessReceipt/__init__.py   Function code: read_receipt, extract, categorize, main
  ProcessReceipt/function.json HTTP trigger, POST, function key
  requirements.txt
  local.settings.example.json
web/
  app.py                       Flask app: dashboard and upload routes
  templates/index.html
  static/app.css, app.js
  Dockerfile
  preview.py                   Local preview with sample data
burst.py                       Load test
```

## Run it

You need an Azure Storage account (container `receipts`, table `expenses`), a Document Intelligence resource and a gpt-4.1-mini deployment in Foundry  .

Function:

```
cd function
cp local.settings.example.json local.settings.json
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
func start
```

Website:

```
cd web
docker buildx build --platform linux/amd64 -t receipt-tracker .
docker run -p 8080:80 -e STORAGE_CONNECTION="..." -e FUNCTION_URL="..." receipt-tracker
```

Load test:

```
python burst.py https://<your-site> 400
```

## What we learned

- Contributor on a resource group cannot register resource providers, so the AI services moved to a second subscription, linked only by a connection string.
- Student subscriptions limit regions, so shared resources went to a region allowed for both of us.
- Flex Consumption rejects `FUNCTIONS_WORKER_RUNTIME`, and Express Container Apps environments do not support Azure Monitor logs.
- An Apple-silicon Mac builds ARM images, while Azure runs amd64.
- Document Intelligence reads precisely, and the LLM fills in what it misses.

## Next steps

User login with Microsoft Entra ID, live exchange rates, monthly budgets with alerts, managed identities instead of keys  .
