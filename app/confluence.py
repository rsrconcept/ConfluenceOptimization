"""Confluence Cloud client (REST API with basic auth: email + API token)."""
import logging
import re

import httpx

from app.config import settings
from app.text import keywords, stem

logger = logging.getLogger(__name__)

HIGHLIGHT = re.compile(r"@@@(?:end)?hl@@@")


class ConfluenceError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def wiki_url(base_url: str) -> str:
    """Normalise CONFLUENCE_BASE_URL so it works with or without a trailing /wiki."""
    root = base_url.strip().rstrip("/")
    if root.endswith("/wiki"):
        root = root[: -len("/wiki")]
    return f"{root}/wiki" if root else ""


class ConfluenceClient:
    def __init__(self):
        self.wiki = wiki_url(settings.base_url)
        self.client = httpx.AsyncClient(
            auth=(settings.email, settings.token),
            headers={"Accept": "application/json"},
            timeout=30.0,
        )

    async def close(self):
        await self.client.aclose()

    def _require_credentials(self):
        missing = [
            name
            for name, value in (
                ("CONFLUENCE_BASE_URL", self.wiki),
                ("CONFLUENCE_EMAIL", settings.email),
                ("CONFLUENCE_API_TOKEN", settings.token),
            )
            if not value
        ]
        if missing:
            raise ConfluenceError(f"Missing {', '.join(missing)} in .env")

    async def _get(self, path: str, params: dict | None = None) -> dict:
        self._require_credentials()
        try:
            r = await self.client.get(f"{self.wiki}{path}", params=params)
        except httpx.HTTPError as e:
            raise ConfluenceError(f"Could not reach Confluence: {e}") from e
        # An unauthenticated call is redirected to the login page instead of returning 401.
        if r.status_code == 401 or r.is_redirect:
            raise ConfluenceError("Confluence rejected the email or API token", 401)
        if r.status_code == 403:
            raise ConfluenceError("This account is not allowed to view that content", 403)
        if r.status_code == 404:
            raise ConfluenceError("Page not found", 404)
        if r.status_code >= 400:
            raise ConfluenceError(f"Confluence returned an error ({r.status_code})", r.status_code)
        return r.json()

    async def spaces(self) -> list[dict]:
        data = await self._get("/api/v2/spaces", {"limit": 250})
        return data.get("results", [])

    async def _cql(self, cql: str, limit: int) -> list[dict]:
        data = await self._get("/rest/api/search", {"cql": cql, "limit": limit})
        pages = []
        for r in data.get("results", []):
            content = r.get("content") or {}
            if not content.get("id"):
                continue
            link = (content.get("_links") or {}).get("webui") or ""
            pages.append(
                {
                    "id": str(content["id"]),
                    "title": HIGHLIGHT.sub("", r.get("title") or content.get("title") or "Untitled"),
                    "url": f"{self.wiki}{link}",
                    "space": (r.get("resultGlobalContainer") or {}).get("title", ""),
                    "updated": (r.get("lastModified") or "")[:10],
                }
            )
        return pages

    async def search(self, query: str, limit: int | None = None) -> list[dict]:
        """Find pages for a natural-language query: all keywords first, then any keyword."""
        limit = limit or settings.max_pages
        by_stem: dict[str, str] = {}
        for k in keywords(query):
            by_stem.setdefault(stem(k), k)  # team / teams -> one search word
        terms = list(by_stem.values())[:8]
        if not terms:
            return []

        scope = "type in (page, blogpost)"
        space_keys = [k.strip() for k in settings.confluence_space_keys.split(",") if re.fullmatch(r"[\w~\-]+", k.strip())]
        if space_keys:
            scope += " AND space in (" + ", ".join(f'"{k}"' for k in space_keys) + ")"

        pages = await self._cql(f'{scope} AND text ~ "{" ".join(terms)}"', limit)
        if not pages and len(terms) > 1:
            any_term = " OR ".join(f'text ~ "{t}"' for t in terms)
            pages = await self._cql(f"{scope} AND ({any_term})", limit)
        return pages

    async def get_page(self, page_id: str) -> dict:
        data = await self._get(f"/api/v2/pages/{page_id}", {"body-format": "storage"})
        link = (data.get("_links") or {}).get("webui") or ""
        return {
            "id": str(data["id"]),
            "title": data.get("title", "Untitled"),
            "url": f"{self.wiki}{link}",
            "updated": ((data.get("version") or {}).get("createdAt") or "")[:10],
            "body": ((data.get("body") or {}).get("storage") or {}).get("value", ""),
        }
