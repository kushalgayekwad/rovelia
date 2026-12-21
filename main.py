from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from db import init_db, list_jobs, update_status
from ingest import run_ingestion

INDEX_FILE = Path(__file__).parent / "index.html"
scheduler = BackgroundScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    scheduler.add_job(
        run_ingestion, "interval", hours=4, id="auto_ingest", replace_existing=True
    )
    scheduler.start()
    yield
    scheduler.shutdown()


app = FastAPI(title="Rovelia Backend", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class StatusUpdate(BaseModel):
    status: str


@app.get("/")
def serve_home():
    if INDEX_FILE.exists():
        return FileResponse(INDEX_FILE)
    return {"status": "Rovelia API running", "docs": "/docs"}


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
