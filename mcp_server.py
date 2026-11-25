"""Knowledge Agent as an MCP server, so GitHub Copilot Chat (VS Code, Agent mode) can use it.

VS Code starts this automatically from .vscode/mcp.json. It talks over stdin/stdout, so it
must never print to stdout: logs go to stderr.

Tools:
  ask_confluence(question)            answer from Confluence, with sources
  search_confluence(query)            list matching pages with links
  read_confluence_page(page)          full facts of one page (id or URL)
  explain_document(path, level)       simple, structured explanation of a local file
"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp.server.fastmcp import FastMCP  # noqa: E402

from app.agent import make_agent  # noqa: E402
from app.confluence import ConfluenceError  # noqa: E402
from app.documents import UploadRejected  # noqa: E402
from app.markdown import answer_md, explanation_md  # noqa: E402

logging.basicConfig(level="WARNING", stream=sys.stderr)

mcp = FastMCP("knowledge-agent")


agent = make_agent()


@mcp.tool()
async def ask_confluence(question: str) -> str:
    """Answer a question from the team's Confluence pages. Returns short cited points and
    a Sources list with page links. Quote the answer as given; do not add facts that are not in it."""
    try:
        return answer_md(await agent.ask(question, scope="confluence"))
    except (ConfluenceError, ValueError) as e:
        return f"Error: {getattr(e, 'message', str(e))}"


@mcp.tool()
async def search_confluence(query: str) -> str:
    """Find Confluence pages that match a query. Returns titles, spaces and links."""
    try:
        pages = await agent.search(query)
    except ConfluenceError as e:
        return f"Error: {e.message}"
    if not pages:
        return "No pages found."
    return "\n".join(f"- [{p['title']}]({p['url']}) — {p['space']}, updated {p['updated']}" for p in pages)


@mcp.tool()
async def read_confluence_page(page: str) -> str:
    """Read one Confluence page by numeric id or by its URL. Returns its steps and facts."""
    try:
        p = await agent.read_page(page)
    except ConfluenceError as e:
        return f"Error: {e.message}"
    lines = [f"# {p['title']}", f"{p['url']}", ""]
    if p["steps"]:
        lines += ["## Steps", *[f"{i}. {s}" for i, s in enumerate(p["steps"], 1)], ""]
    lines += ["## Facts", *[f"- {f}" for f in p["facts"]]]
    return "\n".join(lines)


@mcp.tool()
async def explain_document(path: str, level: str = "simple") -> str:
    """Explain a local document (PDF, DOCX, TXT, MD, CSV, JSON, LOG) in simple terms:
    one sentence, key numbers, summary, actions, warnings and a section map. level: simple | detailed."""
    try:
        return explanation_md(await agent.explain_path(path, "detailed" if level == "detailed" else "simple"))
    except (UploadRejected, FileNotFoundError, ValueError) as e:
        return f"Error: {e}"


if __name__ == "__main__":
    mcp.run()  # stdio
