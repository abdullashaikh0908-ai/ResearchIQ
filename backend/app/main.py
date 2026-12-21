import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import FRONTEND_ORIGIN, UPLOAD_DIR
from .database import check_database
from .routes.auth import router as auth_router
from .routes.papers import router as papers_router
from .routes.insights import router as insights_router
app = FastAPI(title="ResearchIQ API", version="2.0.0", description="Personal AI research paper workspace")
app.add_middleware(CORSMiddleware, allow_origins=list({FRONTEND_ORIGIN, "http://localhost:5173", "http://127.0.0.1:5173"}), allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(auth_router); app.include_router(papers_router); app.include_router(insights_router)
@app.on_event("startup")
def startup():
    os.makedirs(UPLOAD_DIR, exist_ok=True); check_database()
@app.get("/")
def root(): return {"name": "ResearchIQ API", "status": "running", "docs": "/docs"}
@app.get("/api/health")
def health():
    try: check_database(); return {"status": "ok", "database": "connected"}
    except Exception: return {"status": "degraded", "database": "unavailable"}
