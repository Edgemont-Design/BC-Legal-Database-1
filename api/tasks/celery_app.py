from celery import Celery
from config import settings

celery_app = Celery(
    "bc_legal",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["tasks.ingestion", "tasks.embed"],
)

celery_app.conf.task_routes = {
    "tasks.ingestion.*": {"queue": "ingestion"},
    "tasks.embed.*":     {"queue": "embeddings"},
}

celery_app.conf.beat_schedule = {
    "sync-canlii-daily": {
        "task": "tasks.ingestion.sync_canlii",
        "schedule": 86400,  # seconds (once per day)
    },
}
