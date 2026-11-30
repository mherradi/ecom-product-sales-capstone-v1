


# ================================================================================================================
# Imported modules and dependencies
# ================================================================================================================


from datetime import datetime, timezone
import csv , json , os
import io
# Create an in-memory text buffer

from google.cloud import bigquery, storage

import yaml

import functions_framework
#  Functions Framework

from scraper import scrape_shop

# ================================================================================================================
# Configuration loading — Connecting YAML with Python
# ================================================================================================================

CONFIG_DIR = os.path.join(os.path.dirname(__file__), "config")
# This line determines where your YAML files are stored.



def _load_yaml(name: str) -> dict:
    with open(os.path.join(CONFIG_DIR, name), encoding="utf-8") as f:
        return yaml.safe_load(f)

GCS_CONFIG = _load_yaml("gcs.yaml")
DATASET_CONFIG = _load_yaml("dataset.yaml")
TABLE_CONFIG = _load_yaml("table.yaml")

# ================================================================================================================
# Environment variables and resource identification
# ================================================================================================================


PROJECT_ID = os.environ["PROJECT_ID"]

BUCKET_NAME = f"{PROJECT_ID}-{GCS_CONFIG['bucket_name']}"

DATASET_ID = DATASET_CONFIG["dataset_id"]
TABLE_ID = TABLE_CONFIG["table_id"]


_FIELD_NAMES = [f["name"] for f in TABLE_CONFIG["schema"]]

_JSON_FIELDS = {
    f["name"] for f in TABLE_CONFIG["schema"]
    if f["type"] == "JSON"
}

_TIMESTAMP_FIELDS = {
    f["name"] for f in TABLE_CONFIG["schema"]
    if f["type"] == "TIMESTAMP"
}


# ================================================================================================================
# Load existing state (for the incremental skip-if-unchanged logic)
# ================================================================================================================

def _load_known_state() -> dict[str, dict]:
    """This creates a client that allows your Python application to interact with BigQuery, to Load the existing state 
    from BigQuery to determine which product URLs have already been processed."""
    
    client = bigquery.Client(project=PROJECT_ID)
    table_ref = f"{PROJECT_ID}.{DATASET_ID}.{TABLE_ID}"

    try:
        rows = client.query(
            f"SELECT * FROM `{table_ref}`"
        ).result()

    except Exception as exc:
        print(
            f"Could not read existing state ({exc}) "
            "-- treating this as a cold-start crawl."
        )
        return {}

    # Convert BigQuery rows into Python dictionaries

    known = {}

    for row in rows:
        d = dict(row.items())

        for field in _TIMESTAMP_FIELDS:
            if d.get(field) is not None:
                d[field] = d[field].isoformat()

        known[d["source_url"]] = d

    return known


# ================================================================================================================
# Helper functions for CSV conversion and GCS upload
# ================================================================================================================


def _rows_to_csv(rows: list[dict]) -> str:
    """This function takes a list of dictionaries (rows) and converts them into a CSV formatted string. """
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=_FIELD_NAMES)
    writer.writeheader()
    for row in rows:
        out = {}
        for field in _FIELD_NAMES:
            value = row.get(field)
            if field in _JSON_FIELDS and value is not None:
                value = json.dumps(value)
            out[field] = value
        writer.writerow(out)
    return buffer.getvalue()


def _upload_to_gcs(csv_text: str, object_name: str) -> str:
    """This function uploads a CSV formatted string to Google Cloud Storage (GCS) as a blob (object) in a specified bucket. """
    client = storage.Client(project=PROJECT_ID)
    blob = client.bucket(BUCKET_NAME).blob(object_name)
    blob.upload_from_string(csv_text, content_type="text/csv")
    return f"gs://{BUCKET_NAME}/{object_name}"


# ================================================================================================================
# Load GCS -> landing table (full replace every run)
# ================================================================================================================

def _upload_to_gcs(csv_text: str, object_name: str) -> str:
    """Uploads a CSV string to Google Cloud Storage (GCS) and returns the GCS URI of the uploaded object."""
    client = storage.Client(project=PROJECT_ID)

    blob = client.bucket(BUCKET_NAME).blob(object_name)

    blob.upload_from_string(
        csv_text,
        content_type="text/csv"
    )

    return f"gs://{BUCKET_NAME}/{object_name}"


def _schema() -> list[bigquery.SchemaField]:
    """This function generates a BigQuery schema based on the TABLE_CONFIG loaded from the YAML configuration file. """
    return [
        bigquery.SchemaField(
            f["name"],
            f["type"],
            mode=f.get("mode", "NULLABLE")
        )
        for f in TABLE_CONFIG["schema"]
    ]


def _load_gcs_to_bigquery(gcs_uri: str) -> int:
    """This function loads data from a CSV file stored in Google Cloud Storage (GCS) into a BigQuery table. """
    client = bigquery.Client(project=PROJECT_ID)

    target_ref = f"{PROJECT_ID}.{DATASET_ID}.{TABLE_ID}"

    job_config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.CSV,
        skip_leading_rows=1,
        schema=_schema(),
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        allow_quoted_newlines=True,
    )

    load_job = client.load_table_from_uri(
        gcs_uri,
        target_ref,
        job_config=job_config
    )

    load_job.result()

    return load_job.output_rows


# ================================================================================================================
# The entry point : put everything together.
# ================================================================================================================

def _int_arg(request, name: str) -> int | None:
    """This function retrieves an integer argument from the request's query parameters. If the argument is not present 
    or cannot be converted to an integer, it returns None."""
    value = request.args.get(name) if request else None
    return int(value) if value else None


@functions_framework.http
def collect_shop_products(request):
    """This is the main entry point for the Google Cloud Function. It orchestrates the scraping of product data from an
    """

    # Step 1 — Load the previous state
    known_state = _load_known_state() 

    # Step 2 — Scrape the shop for product data
    rows = scrape_shop(
        max_subcategories=_int_arg(request, "max_subcategories"),
        max_pages=_int_arg(request, "max_pages"),
        known_state=known_state,
    )

    # Step 3 — Handle an empty result
    if not rows:
        return {"status": "no_data", "rows_scraped": 0}, 200


    # Step 4 — Count new and changed products
    new_or_changed = sum(
        1 for r in rows
        if r["source_url"] not in known_state or known_state[r["source_url"]]["content_hash"] != r["content_hash"]
    )

    # Step 5 — Upload the scraped data to GCS and then load it into BigQuery
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    gcs_uri = _upload_to_gcs(_rows_to_csv(rows), f"shop/products/{timestamp}.csv")
    loaded_rows = _load_gcs_to_bigquery(gcs_uri)


    # Step 6 — Return a summary of the operation & the HTTP response
    return {
        "status": "ok",
        "rows_scraped": len(rows),
        "new_or_changed": new_or_changed,
        "skipped_unchanged": len(rows) - new_or_changed,
        "gcs_uri": gcs_uri,
        "rows_loaded": loaded_rows,
        "table": f"{PROJECT_ID}.{DATASET_ID}.{TABLE_ID}",
    }, 200