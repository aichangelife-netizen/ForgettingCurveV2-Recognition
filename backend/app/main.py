from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.activation import router as activation_router
from app.api.curves import router as curves_router
from app.api.delayed_recall import router as delayed_recall_router
from app.api.experiments import router as experiments_router
from app.api.languages import router as languages_router
from app.api.learning import router as learning_router
from app.api.participants import router as participants_router
from app.api.research import router as research_router
from app.core.config import settings

app = FastAPI(title="ForgettingCurve V2")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3001",
        "http://localhost:3000",
        "http://localhost:3001",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Accept", "Content-Type"],
)
app.include_router(experiments_router)
app.include_router(activation_router)
app.include_router(curves_router)
app.include_router(delayed_recall_router)
app.include_router(languages_router)
app.include_router(learning_router)
app.include_router(participants_router)
app.include_router(research_router)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content=exc.detail)

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": "http_error",
                "message": str(exc.detail),
            }
        },
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": settings.service_name}
