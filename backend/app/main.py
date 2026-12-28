
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import FRONTEND_ORIGIN, UPLOAD_DIR
from .database import check_database
from .routes.auth import router as auth_router
from .routes.papers import router as papers_router
from .routes.insights import router as insights_router


app = FastAPI(
    title="ResearchIQ API",
    version="2.0.0",
    description="Personal AI research paper workspace"
)

# CORS Configuration
allowed_origins = [
    "https://research-iq-ashy.vercel.app",
    "https://research-iq-git-main-abd-d55b.vercel.app",
    "https://research-6ljo90v49-abd-d55b.vercel.app",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

# Include configured frontend origin if available
if FRONTEND_ORIGIN:
    allowed_origins.append(FRONTEND_ORIGIN.rstrip("/"))

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(set(allowed_origins)),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Register API routes
app.include_router(auth_router)
app.include_router(papers_router)
app.include_router(insights_router)


# Startup event
@app.on_event("startup")
def startup():
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    check_database()


# Root endpoint
@app.get("/")
def root():
    return {
        "name": "ResearchIQ API",
        "status": "running",
        "docs": "/docs"
    }


# Health check endpoint
@app.get("/api/health")
def health():
    try:
        check_database()
        return {
            "status": "ok",
            "database": "connected"
        }
    except Exception:
        return {
            "status": "degraded",
            "database": "unavailable"
        }
