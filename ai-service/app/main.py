# pyright: reportMissingImports=false

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.v1.chat import router as chat_router
from app.api.v1.products import router as product_router
from app.core.exceptions import AIServiceError
from app.core.redis import close_redis
from app.services.product_client import close_product_client
from app.services.vector_store import close_vector_store

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    await close_redis()
    await close_product_client()
    await close_vector_store()


app = FastAPI(
    title="QuantumShop AI Service",
    description="AI-powered services for QuantumShop",
    version="1.3.0",
    lifespan=lifespan,
)


@app.get("/")
async def root():
    return {
        "service": "QuantumShop AI Service",
        "status": "running"
    }


@app.get("/health")
async def health():
    return {"status": "UP"}


app.include_router(
    chat_router,
    prefix="/api/v1/ai",
    tags=["AI Assistant"],
)

app.include_router(
    product_router,
    prefix="/api/v1/ai",
    tags=["AI Assistant"],
)


@app.exception_handler(AIServiceError)
async def ai_service_error_handler(_request: Request, exc: AIServiceError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.error_code, "detail": exc.message},
        headers=exc.headers,
    )
