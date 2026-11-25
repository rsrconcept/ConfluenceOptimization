"""Text helpers: keyword extraction and turning Confluence page HTML into plain blocks."""
import re

from bs4 import BeautifulSoup

STOPWORDS = frozenset(
    """a an and are as at be but by can could do does for from had has have how i if in into is it its me my
    of on or our should so than that the their them then there these they this to us was we were what when where
    which who why will with would you your tell about please give show explain
    after before many much number page pages read reading""".split()
)

HEADINGS = ["h1", "h2", "h3", "h4", "h5", "h6"]
SUFFIXES = ("ations", "ation", "ments", "ment", "ings", "ing", "ed", "s")
MAX_LINE = 60  # a line-broken paragraph is treated as a list only if every line is short


def stem(word: str) -> str:
    """Light stemmer so deploy / deployed / deployment and service / services match."""
    w = word.lower()
    for suffix in SUFFIXES:
        if w.endswith(suffix) and len(w) - len(suffix) >= 4:
            w = w[: -len(suffix)]
            break
    return w[:-1] if len(w) > 4 and w.endswith("e") else w


def keywords(text: str) -> list[str]:
    seen: dict[str, None] = {}
    for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9_\-.]*[A-Za-z0-9]|[A-Za-z0-9]", text):
        w = w.lower().strip(".-_")
        if len(w) > 1 and w not in STOPWORDS:
            seen[w] = None
    return list(seen)


def tokens(text: str) -> set[str]:
    """Stemmed word set; hyphenated words also contribute their parts (pre-deploy -> deploy)."""
    out: set[str] = set()
    for k in keywords(text):
        out.add(stem(k))
        parts = re.split(r"[-_.]", k)
        if len(parts) > 1:
            out.update(stem(p) for p in parts if len(p) > 1)
    return out


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def count_noun(question: str) -> str | None:
    """For 'how many team members are there...' return 'team members'; None if it isn't a counting question."""
    q = question.lower()
    if not re.search(r"\bhow many\b|\bnumber of\b|\bcount\b", q):
        return None
    m = re.search(
        r"(?:how many|number of)\s+([a-z][a-z\- ]*?)(?=\s+(?:are|is|do|does|did|have|has|were|was|will|can|in|on|of|at|after|before|there)\b|\?|$)",
        q,
    )
    return m.group(1).strip() if m else "items"


def parse_html(html: str) -> dict:
    """Parse page storage HTML.

    Returns {"blocks": [{"text", "heading"}], "lists": [{"heading", "items"}] (ordered lists = steps),
    "groups": [{"heading", "items", "kind"}] (any list, line-broken paragraph or table = countable)}.
    """
    soup = BeautifulSoup(html or "", "html.parser")
    for t in soup(["script", "style"]):
        t.decompose()
    for br in soup.find_all("br"):
        br.replace_with("\n")

    blocks: list[dict] = []
    groups: list[dict] = []
    heading = ""

    def previous_heading(el) -> str:
        h = el.find_previous(HEADINGS)
        return clean(h.get_text(" ")) if h else ""

    for el in soup.find_all(HEADINGS + ["p", "li", "tr"]):
        if el.name in HEADINGS:
            heading = clean(el.get_text(" "))
            continue
        if el.name in ("p", "li") and el.find_parent(["td", "th"]):
            continue
        if el.name == "p" and el.find_parent("li"):
            continue
        if el.name == "li" and el.find("li"):
            continue
        if el.name == "tr":
            cells = [clean(c.get_text(" ")) for c in el.find_all(["td", "th"])]
            text = " | ".join(c for c in cells if c) if el.find("td") else ""
        else:
            lines = [clean(x) for x in el.get_text(" ").split("\n") if clean(x)]
            if el.name == "p" and len(lines) >= 2 and all(len(x) <= MAX_LINE for x in lines):
                groups.append({"heading": heading, "items": lines, "kind": "lines"})
                text = ", ".join(lines)
            else:
                text = " ".join(lines)
        if text:
            blocks.append({"text": text, "heading": heading})

    lists = []
    for lst in soup.find_all(["ol", "ul"]):
        if lst.find_parent(["ol", "ul"]):
            continue
        items = [clean(li.get_text(" ")) for li in lst.find_all("li", recursive=False)]
        items = [i for i in items if i]
        if len(items) < 2:
            continue
        entry = {"heading": previous_heading(lst), "items": items}
        groups.append({**entry, "kind": "list"})
        if lst.name == "ol":
            lists.append(entry)

    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = [clean(c.get_text(" ")) for c in tr.find_all("td")]
            if cells and cells[0]:
                rows.append(cells[0])
        if len(rows) >= 2:
            groups.append({"heading": previous_heading(table), "items": rows, "kind": "table"})

    return {"blocks": blocks, "lists": lists, "groups": groups}
