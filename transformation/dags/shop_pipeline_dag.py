"""
shop_pipeline -- Cloud Composer DAG for capstone v2.

Two tasks, one dependency: collect first, transform second.

  trigger_collect   -- calls the collect/ Cloud Run function over HTTP
                       (authenticated with an ID token, the function is
                       private). It scrapes the shop, lands a CSV in GCS
                       and loads it into shop_landing.products.
    >> dbt_build    -- `dbt build`: snapshot + curated -> marts -> analyses,
                       running every test right after the model it covers.

Deployed entirely by Terraform (terraform/transformation.tf): this file
goes to the environment's dags/ folder, transformation/dbt/ to data/dbt/,
and COLLECT_FUNCTION_URL / CAPSTONE_PROJECT_ID / CAPSTONE_REGION are set
as environment variables -- nothing project-specific is hardcoded here.

dbt runs in its own throwaway virtualenv created by the task: dbt-core /
dbt-bigquery pin dependency versions that conflict with Composer 3's
Airflow, so installing them as environment PyPI packages fails (Google's
documented fix for this exact error:
https://cloud.google.com/composer/docs/troubleshooting-package-installation).
"""
import os
from datetime import datetime

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator

COLLECT_FUNCTION_URL = os.environ.get("COLLECT_FUNCTION_URL", "")
DBT_PROJECT_DIR = "/home/airflow/gcs/data/dbt"  # where Composer mounts the bucket's data/dbt/
DBT_WORK_DIR = "/tmp/dbt_project"                # local copy: dbt writes target/ and logs/


def trigger_collect(**_) -> None:
    """Calls the collect function with an authenticated ID token -- the
    standard way one GCP service calls another private Cloud Run service.
    Raises (failing the task) on any non-2xx response."""
    import google.auth.transport.requests
    import google.oauth2.id_token
    import requests

    auth_req = google.auth.transport.requests.Request()
    id_token = google.oauth2.id_token.fetch_id_token(auth_req, COLLECT_FUNCTION_URL)

    response = requests.post(
        COLLECT_FUNCTION_URL,
        headers={"Authorization": f"Bearer {id_token}"},
        timeout=900,  # matches the function's timeout_seconds
    )
    response.raise_for_status()
    print(response.json())


with DAG(
    dag_id="shop_pipeline",
    description="Collect products from the test e-commerce shop, then dbt build landing -> curated -> marts.",
    schedule="@daily",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    default_args={"owner": "data-eng-bootcamp", "retries": 1},
    tags=["capstone", "v2", "shop", "dbt"],
) as dag:

    trigger_collect_task = PythonOperator(
        task_id="trigger_collect",
        python_callable=trigger_collect,
    )

    dbt_build_task = BashOperator(
        task_id="dbt_build",
        bash_command=(
            "set -e && "
            # Fresh isolated venv every run -- dbt's pinned dependencies
            # never touch Airflow's own environment.
            "python -m venv /tmp/dbt_venv && "
            "/tmp/dbt_venv/bin/pip install --quiet 'dbt-core==1.8.*' 'dbt-bigquery==1.8.*' && "
            # Work on a local copy: the data/ folder is a GCS mount, slow
            # and not meant for dbt's target/ and logs/ churn.
            f"rm -rf {DBT_WORK_DIR} && cp -r {DBT_PROJECT_DIR} {DBT_WORK_DIR} && "
            f"cd {DBT_WORK_DIR} && "
            # profiles.yml reads CAPSTONE_PROJECT_ID / CAPSTONE_REGION,
            # which Terraform set on the environment -- inherited here.
            "/tmp/dbt_venv/bin/dbt build --profiles-dir . --project-dir ."
        ),
    )

    trigger_collect_task >> dbt_build_task