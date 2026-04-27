"""
Celery tasks that wrap the ingestion scripts so they can run on a schedule
or be triggered via the API.
"""
import subprocess
import sys
from tasks.celery_app import celery_app


@celery_app.task(name="tasks.ingestion.sync_canlii")
def sync_canlii(jurisdiction: str = "scc", max_records: int = 500):
    subprocess.run(
        [sys.executable, "/app/../ingestion/canlii_ingester.py",
         "--jurisdiction", jurisdiction, "--max", str(max_records)],
        check=True,
    )


@celery_app.task(name="tasks.ingestion.sync_bc_laws")
def sync_bc_laws(max_records: int = 200):
    subprocess.run(
        [sys.executable, "/app/../ingestion/bc_laws_ingester.py",
         "--max", str(max_records)],
        check=True,
    )
