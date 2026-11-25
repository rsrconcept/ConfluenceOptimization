"""Knowledge agent: finds Confluence pages and picks the most relevant passages. No LLM involved."""
import asyncio
import logging
import math
import re

from app.config import settings
from app.confluence import ConfluenceClient, ConfluenceError
from app.documents import DocumentExplainer, DocumentParser
from app.text import count_noun, keywords, parse_html, stem, tokens

logger = logging.getLogger(__name__)

NOT_FOUND = "I couldn't find this in the provided sources."
MAX_FACTS = 5
MAX_STEPS = 10
MAX_COUNT_ITEMS = 30
MAX_LEN = 280
FACT_CUTOFF = 0.5  # a key point must score at least this fraction of the best passage
LIST_CUTOFF = 0.8  # same for showing an ordered list as steps


def _shorten(text: str) -> str:
    if len(text) <= MAX_LEN:
        return text
    cut = text[:MAX_LEN]
    end = max(cut.rfind(". "), cut.rfind("; "))
    return cut[: end + 1] if end > 80 else cut.rstrip() + "…"


class KnowledgeAgent:
    def __init__(self):
        self.confluence = ConfluenceClient()

    async def ask(self, question: str, scope: str = "confluence") -> dict:
        question = question.strip()
        if not question:
            raise ValueError("Question cannot be empty")
        terms = {stem(k): k for k in keywords(question)}  # stem -> word as the user typed it
        words = keywords(question)
        compounds = set()
        for first, second in zip(words, words[1:]):  # "roll back" must also match "rollback"
            stemmed = stem(first + second)
            if stemmed not in terms:
                terms[stemmed] = first + second
                compounds.add(stemmed)
        plain = [t for t in terms if t not in compounds]

        found = await self.confluence.search(question, limit=settings.max_pages)
        if not found:
            return {"answer": NOT_FOUND, "steps": [], "facts": [], "sources": []}

        results = await asyncio.gather(*(self.confluence.get_page(p["id"]) for p in found), return_exceptions=True)
        pages = [r for r in results if not isinstance(r, Exception)]
        if not pages:
            raise next(r for r in results if isinstance(r, ConfluenceError))

        parsed_pages = []
        for page in pages:
            parsed = parse_html(page["body"])
            for b in parsed["blocks"]:
                b["tok"], b["htok"] = tokens(b["text"]), tokens(b["heading"])
            page["ttok"] = tokens(page["title"])
            page["tok"] = page["ttok"].union(*(b["tok"] for b in parsed["blocks"]))
            parsed_pages.append((page, parsed))

        # Rare words (RPO, timeout) count for more than words found everywhere (the product name).
        all_blocks = [b for _, p in parsed_pages for b in p["blocks"]]
        weight = {
            t: math.log(1 + len(all_blocks) / (1 + sum(1 for b in all_blocks if t in b["tok"])))
            * (2 if t in compounds else 1)  # an exact joined word is far more specific than its parts
            for t in terms
        }

        def score_text(tok: set, htok: set, page: dict) -> float:
            base = sum(weight[t] for t in terms if t in tok) + sum(weight[t] for t in terms if t in htok and t not in tok)
            if not base:
                # The question names this page ("the Team Members page") but its body repeats none of the words.
                if plain and all(t in page["ttok"] for t in plain):
                    base = 0.8 * sum(weight[t] for t in plain)
                else:
                    return 0.0
            title = sum(weight[t] for t in terms if t in page["ttok"] and t not in tok)
            coverage = sum(weight[t] for t in terms if t in page["tok"])
            return base + 0.3 * title + 0.5 * coverage

        candidates, best_list = [], (0.0, None, None)
        for page, parsed in parsed_pages:
            for b in parsed["blocks"]:
                s = score_text(b["tok"], b["htok"], page)
                if s and len(b["text"]) < 25:
                    s *= 0.5
                if s:
                    candidates.append((s, b["text"], page))
            for lst in parsed["lists"]:
                s = score_text(tokens(" ".join(lst["items"])), tokens(lst["heading"]), page)
                if s > best_list[0]:
                    best_list = (s, lst, page)

        if not candidates:
            return {"answer": NOT_FOUND, "steps": [], "facts": [], "sources": []}

        candidates.sort(key=lambda c: c[0], reverse=True)
        top_score, top_text, answer_page = candidates[0]
        answer_text, counted = top_text, []

        # "How many team members ...": count the items of the best matching list / table / line-broken paragraph.
        noun = count_noun(question)
        if noun:
            noun_terms = {stem(w) for w in keywords(noun)}
            best_group = (0.0, None, None)
            for page, parsed in parsed_pages:
                for g in parsed["groups"]:
                    tok, htok = tokens(" ".join(g["items"])), tokens(g["heading"])
                    if not noun_terms & (tok | htok | page["ttok"]):
                        continue
                    s = score_text(tok, htok, page)
                    if s > best_group[0]:
                        best_group = (s, g, page)
            if best_group[1] and best_group[0] >= LIST_CUTOFF * top_score:
                counted, answer_page = best_group[1]["items"], best_group[2]
                shown = ", ".join(counted[:MAX_COUNT_ITEMS]) + (" …" if len(counted) > MAX_COUNT_ITEMS else "")
                answer_text = f"{len(counted)} {noun}: {shown}"

        numbers: dict[str, int] = {}
        sources: list[dict] = []

        def cite(page: dict) -> int:
            if page["id"] not in numbers:
                numbers[page["id"]] = len(sources) + 1
                source = {k: page[k] for k in ("id", "title", "url", "updated")}
                source["space"] = next((f["space"] for f in found if f["id"] == page["id"]), "")
                sources.append(source)
            return numbers[page["id"]]

        answer_source = cite(answer_page)

        steps, step_source = [], None
        if best_list[1] and best_list[0] >= LIST_CUTOFF * top_score:
            steps = [_shorten(i) for i in best_list[1]["items"][:MAX_STEPS]]
            step_source = cite(best_list[2])

        facts, fact_sources, seen = [], [], {answer_text, top_text, *counted, *(best_list[1]["items"] if steps else [])}
        for s, text, page in [] if counted else candidates[1:]:  # a count answer is complete on its own
            if s < FACT_CUTOFF * top_score:
                break
            if text in seen:
                continue
            seen.add(text)
            facts.append(_shorten(text))
            fact_sources.append(cite(page))
            if len(facts) == MAX_FACTS:
                break

        # Terms that name a page (e.g. a product) but are absent from the page we answered from.
        named = set().union(*(p["ttok"] for p in pages))
        missing = [terms[t] for t in terms if t in named and t not in answer_page["tok"]]
        note = f"Closest match only: the source page doesn't mention {', '.join(missing)}." if missing else None

        return {
            "answer": answer_text if counted else _shorten(answer_text),
            "answer_source": answer_source,
            "note": note,
            "steps": steps,
            "step_source": step_source,
            "facts": facts,
            "fact_sources": fact_sources,
            "sources": sources,
        }

    async def search(self, query: str) -> list[dict]:
        return await self.confluence.search(query)

    async def read_page(self, page_ref: str) -> dict:
        match = re.search(r"/pages/(\d+)", page_ref) or re.fullmatch(r"\s*(\d+)\s*", page_ref)
        if not match:
            raise ConfluenceError("Give a numeric page id or a Confluence page URL")
        page = await self.confluence.get_page(match.group(1))
        parsed = parse_html(page["body"])
        steps = parsed["lists"][0]["items"] if parsed["lists"] else []
        listed = {i for lst in parsed["lists"] for i in lst["items"]}
        facts = [b["text"] for b in parsed["blocks"] if b["text"] not in listed][:30]
        return {"title": page["title"], "url": page["url"], "steps": steps, "facts": facts}

    async def explain_path(self, path: str, level: str = "simple") -> dict:
        doc = await DocumentParser.parse(path)
        return await DocumentExplainer.explain(doc, level)

    async def status(self) -> dict:
        """Connection check for the UI. Never raises."""
        try:
            spaces = await self.confluence.spaces()
        except ConfluenceError as e:
            return {"connected": False, "message": e.message, "site": self.confluence.wiki}
        names = [s.get("name", "") for s in spaces]
        return {"connected": True, "message": f"{len(names)} space(s)", "site": self.confluence.wiki, "spaces": names[:12]}

    async def close(self):
        await self.confluence.close()


_agent = None


def make_agent() -> KnowledgeAgent:
    global _agent
    if _agent is None:
        _agent = KnowledgeAgent()
    return _agent
