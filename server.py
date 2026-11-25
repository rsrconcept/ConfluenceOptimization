"""Start Rabo NextGen Confluence (web app), or check the Confluence connection.

    python server.py           start on http://localhost:8000
    python server.py --check   test the Confluence connection and exit
"""
import asyncio
import logging
import sys

import uvicorn

from app.config import settings
from app.confluence import ConfluenceClient, ConfluenceError

logging.basicConfig(level="INFO", format="%(levelname)s  %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


async def check() -> int:
    print(f"Site:  {settings.base_url or '(missing CONFLUENCE_BASE_URL)'}")
    print(f"Email: {settings.email or '(missing CONFLUENCE_EMAIL)'}")
    print(f"Token: {'set' if settings.token else '(missing CONFLUENCE_API_TOKEN)'}")
    client = ConfluenceClient()
    try:
        spaces = await client.spaces()
    except ConfluenceError as e:
        print(f"\nNOT CONNECTED: {e.message}")
        return 1
    finally:
        await client.close()
    names = ", ".join(s["name"] for s in spaces[:6]) or "no spaces visible to this account"
    print(f"\nCONNECTED: {len(spaces)} space(s): {names}")
    return 0


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(asyncio.run(check()))
    print(f"\n  Rabo NextGen Confluence running: open http://localhost:{settings.port}  (Ctrl+C to stop)\n")
    uvicorn.run("app.web:app", host="127.0.0.1", port=settings.port, log_level="warning")
