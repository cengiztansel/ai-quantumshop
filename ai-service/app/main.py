from fastapi import FastAPI  # type: ignore[import-not-found]
from app.api.v1.chat import router as chat_router

app = FastAPI(
    title="QuantumShop AI Service",
    description="AI-powered services for QuantumShop",
    version="1.0.0"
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
    tags=["AI Assistant"]
)
