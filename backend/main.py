import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import get_settings
from models.contract import Base, engine
from api.contracts import router as contracts_router
from api.chat import router as chat_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create upload directory
    os.makedirs(get_settings().upload_dir, exist_ok=True)
    # Create DB tables
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="ContractSense API",
    description="AI-powered contract review agent for compliance and risk analysis",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(contracts_router, prefix="/api/contracts", tags=["contracts"])
app.include_router(chat_router, prefix="/api/contracts", tags=["chat"])


@app.get("/health")
def health():
    return {"status": "ok", "service": "contractsense-api"}
