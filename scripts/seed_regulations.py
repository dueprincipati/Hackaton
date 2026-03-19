"""
One-time script to seed key EU regulations into Qdrant `regulations` collection.
Run inside the Docker container:
  docker-compose exec api python scripts/seed_regulations.py
"""
import asyncio
import sys
import os

# Allow imports from backend/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from regulations.eurlex_fetcher import fetch_article_by_celex
from ingestion.vector_store import upsert_chunks
from ingestion.chunker import _FALLBACK_SPLITTER
from config import get_settings

# Key regulations relevant for contract review
REGULATIONS_TO_SEED = [
    # GDPR
    {"celex": "32016R0679", "name": "GDPR", "topic": "data_protection"},
    # Late Payments Directive
    {"celex": "32011L0007", "name": "Directive 2011/7/EU (Late Payments)", "topic": "payment"},
    # Commercial Agents Directive
    {"celex": "31986L0653", "name": "Directive 86/653/EEC (Commercial Agents)", "topic": "agency"},
    # Unfair Contract Terms Directive
    {"celex": "31993L0013", "name": "Directive 93/13/EEC (Unfair Contract Terms)", "topic": "consumer_protection"},
    # EU Employment Directive (Transparent & Predictable Working Conditions)
    {"celex": "32019L1152", "name": "Directive 2019/1152 (Transparent Working Conditions)", "topic": "employment"},
]


async def seed():
    settings = get_settings()
    collection = settings.qdrant_regulations_collection
    print(f"Seeding into Qdrant collection: {collection}")

    for reg in REGULATIONS_TO_SEED:
        print(f"  Fetching {reg['name']} ({reg['celex']})...")
        try:
            doc = await fetch_article_by_celex(reg["celex"])
            chunks = _FALLBACK_SPLITTER.split_text(doc["text"])
            metadatas = [
                {
                    "celex": reg["celex"],
                    "regulation_name": reg["name"],
                    "topic": reg["topic"],
                    "source": "eurlex",
                }
                for _ in chunks
            ]
            upsert_chunks(collection, chunks, metadatas)
            print(f"    ✓ {len(chunks)} chunks inserted for {reg['name']}")
        except Exception as e:
            print(f"    ✗ Failed for {reg['name']}: {e}")

    print("Seeding complete.")


if __name__ == "__main__":
    asyncio.run(seed())
