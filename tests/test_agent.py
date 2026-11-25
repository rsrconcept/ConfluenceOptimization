import pytest
from fastapi.testclient import TestClient

from app import web
from app.agent import NOT_FOUND, KnowledgeAgent
from app.confluence import ConfluenceError, wiki_url
from app.text import parse_html

DEPLOY_HTML = """
<h2>Deploying ShopSphere</h2>
<p>ShopSphere is deployed through the release pipeline.</p>
<ol><li><p>Merge the release branch</p></li><li>Run the deploy pipeline</li><li>Verify the health dashboard</li></ol>
<h2>Contacts</h2>
<table><tr><th>Role</th><th>Name</th></tr><tr><td>On-call</td><td>Priya</td></tr></table>
"""
OTHER_HTML = "<p>Cafeteria opens at 8am and serves lunch until 2pm.</p>"


class FakeConfluence:
    wiki = "https://example.atlassian.net/wiki"

    def __init__(self, found, bodies):
        self.found, self.bodies = found, bodies

    async def search(self, query, limit=None):
        return self.found

    async def get_page(self, page_id):
        title = next((p["title"] for p in self.found if p["id"] == page_id), f"Page {page_id}")
        return {"id": page_id, "title": title, "url": f"{self.wiki}/{page_id}", "updated": "2025-01-01",
                "body": self.bodies[page_id]}

    async def spaces(self):
        raise ConfluenceError("Missing CONFLUENCE_EMAIL in .env")

    async def close(self):
        pass


def make_agent(found, bodies):
    agent = KnowledgeAgent()
    agent.confluence = FakeConfluence(found, bodies)
    return agent


@pytest.mark.parametrize("raw", ["https://x.atlassian.net/wiki", "https://x.atlassian.net/wiki/", "https://x.atlassian.net"])
def test_wiki_url_accepts_base_with_or_without_wiki(raw):
    assert wiki_url(raw) == "https://x.atlassian.net/wiki"


def test_parse_html_lists_tables_and_no_duplicates():
    parsed = parse_html(DEPLOY_HTML)
    assert parsed["lists"] == [{"heading": "Deploying ShopSphere",
                                "items": ["Merge the release branch", "Run the deploy pipeline", "Verify the health dashboard"]}]
    texts = [b["text"] for b in parsed["blocks"]]
    assert texts.count("Merge the release branch") == 1
    assert "On-call | Priya" in texts


async def test_ask_picks_relevant_page_with_steps_and_citations():
    found = [{"id": "1", "title": "Other", "space": "ENG", "url": "u", "updated": ""},
             {"id": "2", "title": "Deploy", "space": "ENG", "url": "u", "updated": ""}]
    agent = make_agent(found, {"1": OTHER_HTML, "2": DEPLOY_HTML})
    result = await agent.ask("How do I deploy ShopSphere?")

    assert [s["id"] for s in result["sources"]] == ["2"]
    assert result["answer_source"] == 1
    assert result["steps"][1] == "Run the deploy pipeline"
    assert result["step_source"] == 1
    assert "Cafeteria" not in " ".join(result["facts"])


TECH_HTML = """
<p>This document describes how ShopSphere is built, configured, run and operated.</p>
<h2>1. Overview</h2><p>ShopSphere handles orders for the storefront.</p>
<h2>8. Deployment</h2>
<p>Database migrations run as a pre-deploy job and must be backward compatible.</p>
<p>Rollback: redeploy the previous image tag.</p>
"""
SHOP_ARCH = "<p>ShopSphere architecture overview.</p><table><tr><td>RPO / RTO</td><td>5 min / 30 min</td></tr></table>"
MEDI_TECH = "<p>MediTrack schedules clinic appointments.</p><p>MediTrack runs on NestJS.</p>"


async def test_ask_prefers_deployment_section_over_generic_intro():
    found = [{"id": "1", "title": "ShopSphere Technical Document", "space": "", "url": "u", "updated": ""}]
    result = await make_agent(found, {"1": TECH_HTML}).ask("How do I deploy ShopSphere?")
    assert "pre-deploy" in result["answer"] or "redeploy" in result["answer"]
    assert result["note"] is None


async def test_ask_warns_when_answer_page_lacks_the_named_product():
    found = [{"id": "1", "title": "ShopSphere Architecture Document", "space": "", "url": "u", "updated": ""},
             {"id": "2", "title": "MediTrack Technical Document", "space": "", "url": "u", "updated": ""}]
    result = await make_agent(found, {"1": SHOP_ARCH, "2": MEDI_TECH}).ask("What are MediTrack's RPO and RTO?")
    assert "5 min / 30 min" in result["answer"]
    assert "meditrack" in result["note"].lower()


async def test_ask_matches_two_word_query_to_compound_word():
    found = [{"id": "1", "title": "MediTrack Technical Document", "space": "", "url": "u", "updated": ""}]
    body = "<p>REDIS_URL | BullMQ backing store | redis://redis:6379</p><h2>8. Deployment</h2><p>Rollback: redeploy the previous image tag.</p>"
    result = await make_agent(found, {"1": body}).ask("How do I roll back MediTrack?")
    assert result["answer"].startswith("Rollback")


async def test_ask_counts_names_on_page_the_question_refers_to_by_title():
    found = [{"id": "1", "title": "FleetPulse Unit Testing Document", "space": "", "url": "u", "updated": ""},
             {"id": "2", "title": "Team Members", "space": "", "url": "u", "updated": ""}]
    bodies = {"1": "<p>UT-001 | test_rules.py | 6 readings at 95 km/h | PASS</p>",
              "2": "<p>Willem <br />Sai<br />Redmer<br />Dhanu<br />Ravi<br />Srikanth<br />Bibhash </p>"}
    result = await make_agent(found, bodies).ask("how many team members are there in the team after reading the Team member page")
    assert result["answer"] == "7 team members: Willem, Sai, Redmer, Dhanu, Ravi, Srikanth, Bibhash"
    assert [s["title"] for s in result["sources"]] == ["Team Members"]
    assert result["facts"] == []


async def test_ask_counts_bullet_and_table_items():
    found = [{"id": "1", "title": "Environments", "space": "", "url": "u", "updated": ""}]
    body = "<h2>Environments</h2><ul><li>dev</li><li>staging</li><li>prod</li></ul>"
    assert (await make_agent(found, {"1": body}).ask("How many environments are there?"))["answer"].startswith("3 environments:")


async def test_ask_says_not_found_when_nothing_matches():
    agent = make_agent([], {})
    assert (await agent.ask("anything"))["answer"] == NOT_FOUND

    agent = make_agent([{"id": "1", "title": "Other", "space": "", "url": "u", "updated": ""}], {"1": OTHER_HTML})
    result = await agent.ask("quarterly revenue forecast")
    assert result["answer"] == NOT_FOUND and result["sources"] == []


def test_web_rejects_empty_question_with_400_and_reports_status():
    web.agent.confluence = FakeConfluence([], {})
    client = TestClient(web.app)

    assert client.post("/api/ask", json={"question": "  "}).status_code == 400
    assert client.get("/").status_code == 200
    status = client.get("/api/status").json()
    assert status["connected"] is False and "CONFLUENCE_EMAIL" in status["message"]
