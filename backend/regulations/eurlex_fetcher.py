"""
EUR-Lex REST API client.

Fetches regulation texts via:
  - SPARQL endpoint for searching/listing
  - Legal content endpoint for full article text
"""
from __future__ import annotations

import httpx

from config import get_settings


_SPARQL_ENDPOINT = "https://publications.europa.eu/webapi/rdf/sparql"
_CONTENT_TEMPLATE = "{base}/EN/TXT/HTML/?uri=CELEX:{celex}"


async def fetch_article_by_celex(celex: str) -> dict[str, str]:
    """
    Fetch a regulation/directive HTML text from EUR-Lex by CELEX number.
    Returns: {"celex": ..., "title": ..., "text": ...}
    """
    settings = get_settings()
    url = _CONTENT_TEMPLATE.format(base=settings.eurlex_base_url, celex=celex)

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(url, follow_redirects=True)
        response.raise_for_status()

    # Strip HTML tags for plain text
    import re
    html = response.text
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s{2,}", " ", text).strip()

    return {
        "celex": celex,
        "url": url,
        "text": text[:50_000],   # cap at 50k chars for embedding
    }


async def search_eurlex(query: str, max_results: int = 5) -> list[dict[str, str]]:
    """
    Search EUR-Lex via SPARQL for regulations matching a query.
    Returns a list of {"celex", "title", "uri"}.
    """
    sparql_query = f"""
    PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
    SELECT DISTINCT ?work ?title ?celex WHERE {{
      ?work cdm:work_has_expression ?expr .
      ?expr cdm:expression_title ?title .
      ?work cdm:resource_legal_id_celex ?celex .
      FILTER(lang(?title) = "en")
      FILTER(contains(lcase(str(?title)), lcase("{query}")))
    }}
    LIMIT {max_results}
    """

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(
            _SPARQL_ENDPOINT,
            params={"query": sparql_query, "format": "application/sparql-results+json"},
            headers={"Accept": "application/sparql-results+json"},
        )
        response.raise_for_status()

    data = response.json()
    results = []
    for binding in data.get("results", {}).get("bindings", []):
        results.append({
            "celex": binding.get("celex", {}).get("value", ""),
            "title": binding.get("title", {}).get("value", ""),
            "uri": binding.get("work", {}).get("value", ""),
        })
    return results
