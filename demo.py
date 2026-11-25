"""Demo script showing Knowledge Agent capabilities."""
import asyncio
import sys
from pathlib import Path

from app.agent import make_agent
from app.confluence import ConfluenceError
from app.documents import UploadRejected


async def demo():
    """Run demo of the Knowledge Agent."""
    print("\n" + "=" * 60)
    print("  KNOWLEDGE AGENT - LOCAL DEMO")
    print("=" * 60 + "\n")

    agent = make_agent()

    print("1️⃣  CONFIGURATION CHECK")
    print("-" * 60)
    try:
        spaces = await agent.confluence.spaces()
        print(f"✓ Connected to Confluence!")
        print(f"  Accessible spaces: {len(spaces)}")
        if spaces:
            print(f"  Spaces: {', '.join(s['name'] for s in spaces[:3])}")
    except ConfluenceError as e:
        print(f"⚠ Confluence not configured: {e.message}")
        print(f"  Set CONFLUENCE_EMAIL and CONFLUENCE_API_TOKEN in .env")

    print("\n2️⃣  SEARCH CAPABILITY")
    print("-" * 60)
    print("Searching for 'deploy'...")
    try:
        results = await agent.search("deploy")
        if results:
            print(f"✓ Found {len(results)} pages:")
            for page in results[:3]:
                print(f"  • {page['title']} ({page['space']})")
        else:
            print("  (No results - Confluence credentials needed)")
    except ConfluenceError as e:
        print(f"  Search requires Confluence: {e.message}")

    print("\n3️⃣  DOCUMENT EXPLANATION")
    print("-" * 60)

    test_txt = Path("/tmp/test_doc.txt")
    test_txt.write_text("""Project Overview
This is a demo document showing the document parsing capabilities.

Key Statistics:
- Budget: $50,000
- Timeline: 6 months
- Team Size: 8 people

Implementation Steps:
1. Set up infrastructure
2. Build core features
3. Test and deploy
4. Monitor and iterate

Important Numbers:
- RPO: 15 minutes
- RTO: 1 hour
- SLA: 99.9%""")

    try:
        result = await agent.explain_path(str(test_txt), level="simple")
        print(f"✓ Document parsed successfully!")
        print(f"  Type: {result['stats']['type']}")
        print(f"  Size: {result['stats']['size']} bytes")
        print(f"  Lines: {result['stats']['lines']}")
        print(f"  One-liner: {result['one_liner']}")
        if result.get("key_numbers"):
            print(f"  Key numbers: {', '.join(result['key_numbers'][:3])}")
    except UploadRejected as e:
        print(f"✗ Document rejected: {e}")
    except Exception as e:
        print(f"✗ Error: {e}")
    finally:
        test_txt.unlink(missing_ok=True)

    print("\n4️⃣  MARKDOWN FORMATTING")
    print("-" * 60)
    from app.markdown import answer_md, explanation_md

    sample_answer = {
        "answer": "This is a sample answer.",
        "facts": ["Fact 1", "Fact 2", "Fact 3"],
        "steps": ["Step 1", "Step 2"],
        "sources": [
            {"title": "Example Page", "url": "https://example.com", "updated": "2024-01-01"}
        ],
    }

    formatted = answer_md(sample_answer)
    print("Formatted answer:\n")
    print(formatted)

    print("\n5️⃣  API ENDPOINTS")
    print("-" * 60)
    print("The server provides these endpoints:")
    print("  GET  /health                    Health check")
    print("  GET  /                          Root / web UI")
    print("  POST /api/ask                   Ask a question")
    print("  POST /api/search                Search pages")
    print("  GET  /api/page/{page_id}        Read a page")
    print("  POST /api/explain               Explain a file")

    print("\n6️⃣  MCP TOOLS (for GitHub Copilot)")
    print("-" * 60)
    print("Available as MCP server for Copilot:")
    print("  • ask_confluence(question)")
    print("  • search_confluence(query)")
    print("  • read_confluence_page(page)")
    print("  • explain_document(path, level)")

    print("\n" + "=" * 60)
    print("  ✓ Demo Complete!")
    print("=" * 60 + "\n")

    await agent.close()


if __name__ == "__main__":
    asyncio.run(demo())
