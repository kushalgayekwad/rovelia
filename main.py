from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from db import init_db, list_jobs, update_status
from ingest import run_ingestion

app = FastAPI(title="ApplyFlow Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Tighten to your local origin if hosted
    allow_methods=["*"],
    allow_headers=["*"],
)


class StatusUpdate(BaseModel):
    status: str


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict[str, str]:
    return {"ok": "true"}


@app.get("/jobs")
def get_jobs(status: str | None = None, limit: int = 100) -> dict:
    return {"jobs": list_jobs(status=status, limit=limit)}


@app.post("/ingest")
def trigger_ingest() -> dict[str, int]:
    return run_ingestion()


@app.patch("/jobs/{job_id}/status")
def set_job_status(job_id: str, payload: StatusUpdate) -> dict[str, str]:
    if not update_status(job_id, payload.status):
        raise HTTPException(status_code=404, detail="Job not found")
    return {"id": job_id, "status": payload.status}
