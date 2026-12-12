import logging
from datetime import datetime, timezone
from uuid import uuid4

from langsmith import Client

from app.config import Settings


def record_review_trace(settings: Settings, run_id: str, started_at: datetime, finding_count: int) -> str | None:
    """Send only allowlisted metadata. Never pass graph state to the tracing client."""
    if not settings.langsmith_api_key or settings.langsmith_tracing.lower() not in {"true", "yes", "1", "on"}:
        return None
    trace_id = uuid4()
    try:
        client = Client(api_key=settings.langsmith_api_key, auto_batch_tracing=False, timeout_ms=2000)
        client.create_run(
            name="terraform_review", run_type="chain", project_name=settings.langsmith_project,
            id=trace_id, inputs={"run_id": run_id}, outputs={"finding_count": finding_count},
            start_time=started_at, end_time=datetime.now(timezone.utc),
        )
        return str(trace_id)
    except Exception:
        logging.getLogger("terragate.review").warning("Could not record review trace for %s", run_id)
        return None
