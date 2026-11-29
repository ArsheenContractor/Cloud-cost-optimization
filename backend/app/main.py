from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from app.routes import health, instances, metrics, processed_metrics, recommendations, analytics, decision, policy, automation, system, resources, learning, explainability, audit, auth
from app.config import settings
from app.services.scheduler import scheduler_service
from app.auth.dependencies import get_current_user

app = FastAPI(
    title=settings.APP_NAME,
    description="Core backend orchestrator and telemetry ingest service.",
    version="1.0.0"
)

@app.on_event("startup")
def startup_event():
    scheduler_service.start()

@app.on_event("shutdown")
def shutdown_event():
    scheduler_service.stop()


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:5175",
        "http://127.0.0.1:5175"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(health.router, tags=["Health Checks"])
app.include_router(auth.router)

# Protected Routers
app.include_router(instances.router, dependencies=[Depends(get_current_user)])
app.include_router(resources.router, dependencies=[Depends(get_current_user)])
app.include_router(metrics.router, dependencies=[Depends(get_current_user)])
app.include_router(processed_metrics.router, dependencies=[Depends(get_current_user)])
app.include_router(recommendations.router, dependencies=[Depends(get_current_user)])
app.include_router(analytics.router, dependencies=[Depends(get_current_user)])
app.include_router(decision.router, dependencies=[Depends(get_current_user)])
app.include_router(policy.router, dependencies=[Depends(get_current_user)])
app.include_router(automation.router, dependencies=[Depends(get_current_user)])
app.include_router(system.router, dependencies=[Depends(get_current_user)])
app.include_router(learning.router, dependencies=[Depends(get_current_user)])
app.include_router(explainability.router, dependencies=[Depends(get_current_user)])
app.include_router(audit.router, dependencies=[Depends(get_current_user)])


@app.get("/")
def read_root():
    return {
        "message": f"Welcome to the {settings.APP_NAME}!",
        "env": settings.APP_ENV,
        "docs_url": "/docs"
    }


if __name__ == "__main__":
    import uvicorn
    import os
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("app.main:app", host=host, port=port, reload=True)


