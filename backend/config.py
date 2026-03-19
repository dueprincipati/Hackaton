from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Vultr Serverless Inference
    vultr_inference_url: str = "https://api.vultrinference.com/v1"
    vultr_api_key: str = ""
    vultr_model: str = "llama-3.1-70b-instruct"

    # Embeddings — Vultr endpoint if available, else local sentence-transformers
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    use_vultr_embeddings: bool = False

    # Qdrant
    qdrant_url: str = "http://localhost:6333"
    qdrant_contracts_collection: str = "contracts"
    qdrant_regulations_collection: str = "regulations"

    # PostgreSQL
    database_url: str = "postgresql://contractsense:contractsense@localhost:5432/contractsense"

    # EUR-Lex
    eurlex_base_url: str = "https://eur-lex.europa.eu"

    # File upload
    upload_dir: str = "./uploads"
    max_upload_size_mb: int = 20
    allowed_extensions: list[str] = [".pdf", ".docx"]

    # Google Drive (STRETCH)
    google_credentials_file: str = ""

    # OneDrive (STRETCH)
    onedrive_client_id: str = ""
    onedrive_client_secret: str = ""
    onedrive_tenant_id: str = ""

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
