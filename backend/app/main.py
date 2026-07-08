from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routes import health, instances, metrics
from app.config import settings

app = FastAPI(
    title=settings.APP_NAME,
    description="Core backend orchestrator and telemetry ingest service.",
    version="1.0.0"
)

# Set up CORS middleware to allow cross-origin requests from frontend dashboard.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(health.router, tags=["Health Checks"])
app.include_router(instances.router)
app.include_router(metrics.router)


@app.get("/")
def read_root():
    return {
        "message": f"Welcome to the {settings.APP_NAME}!",
        "env": settings.APP_ENV,
        "docs_url": "/docs"
    }
