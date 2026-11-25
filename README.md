# Knowledge Agent

Ask a question and get a short, structured answer from your Confluence (rsrconcept.atlassian.net). Every answer shows the page titles and links it came from. You can also drop in a document (PDF, Word, text, Markdown, CSV, JSON or log) and get a simple, visual explanation of it.

You can use it in two places:
- **In the browser**, as a chat app with an orange and deep-blue theme and a money-counter loader.
- **In GitHub Copilot Chat** in VS Code, through four MCP tools. These give the same answers and the same sources.

Answers are picked from your pages, not written by an AI model. Nothing goes to Azure AI or any other LLM. Your token stays in `.env` on your PC.

---

## 1. Start it (Windows)

Prerequisite: Python 3.10 or newer from python.org, with **Add to PATH** ticked.

```powershell
cd C:\path\to\knowledge-agent
.\start.ps1
```

Or double-click **start.bat** if PowerShell blocks scripts.

The first run does four things:
1. It creates `.venv` and installs the packages.
2. It creates `.env` and opens it in Notepad. Fill in two lines, then save and close:
   ```
   CONFLUENCE_EMAIL=you@example.com
   CONFLUENCE_API_TOKEN=<paste your token here>
   ```
   You can create a token at https://id.atlassian.com/manage-profile/security/api-tokens.
3. It checks the connection and prints `CONNECTED: n space(s)`.
4. It opens http://localhost:8000.

To try it without a token, run `.\start.ps1 -Offline`. That mode answers from saved copies of the real pages.

## 2. Use the web app

- **Ask** anything: "How do I deploy ShopSphere?", "What are MediTrack's RPO and RTO?"
  - The first line is the answer.
  - Steps show as a numbered path, and facts show as tiles.
  - The numbered badges link to the source cards. Each card opens the Confluence page.
- **Explain a document**: drop a file on the left panel and press **Explain** (or **Detailed**). You get:
  - one sentence on what it is;
  - stats and a section map;
  - key numbers, a summary and key points;
  - a "What you need to do" checklist and "Watch out for" warnings;
  - terms used;
  - which section each point came from.
- **Ask about your files**: switch the toggle under the chat to **My files**, or keep **All sources** to search Confluence and your files together.
- Uploaded files stay in memory for your browser session only, and are removed after 2 hours or when you press Remove.

## 3. Use it from GitHub Copilot (VS Code)

1. Run `.\start.ps1` once, so `.venv` exists. The web app does not need to keep running.
2. Open this folder in VS Code (**File → Open Folder**).
3. Open `.vscode/mcp.json`, click **Start** above `knowledge-agent` and trust the server when asked.
4. Open Copilot Chat, choose **Agent** mode, and check that the tools icon lists the knowledge-agent tools.
5. Ask:
   ```
   #ask_confluence What is the ShopSphere payment provider timeout?
   #search_confluence MediTrack
   #read_confluence_page https://rsrconcept.atlassian.net/wiki/spaces/MFS/pages/753665
   #explain_document C:\Users\me\Documents\FleetPulse-Technical-Document.docx
   ```

`.github/copilot-instructions.md` gives Copilot the project rules: one engine, no LLM calls, never touch `.env`, offline tests, and PowerShell commands. When Copilot edits the code, it runs the harness before it says it is done.

## 4. The harness (tests and evals)

```powershell
.\test.ps1          # 52 tests + 21 golden questions, offline (what CI runs)
.\test.ps1 -Live    # same tests, then the golden questions against your real Confluence
```

- `tests/` covers:
  - Confluence parsing and its friendly errors (401, 404, 500, missing token);
  - document parsing and explanation;
  - the web API, including per-session file privacy;
  - the MCP tools;
  - every golden case.
- `evals/golden.yaml` holds 21 questions. Each one has the text the answer must contain, the page it must cite, and text it must not contain. Three cases must say "not found".
- `evals/replay.py` replays real page bodies and real search rankings saved from rsrconcept.atlassian.net, so the harness needs no token or network.
- `.github/workflows/ci.yml` runs all of this on every push.

Current result: **52/52 tests, 21/21 evals.** In 17 of the 21, the answer is in the first line.

To add a case, append it to `golden.yaml`. If the page is new, refresh `tests/fixtures/confluence_pages.json` and `search_rankings.json`.

## 5. Troubleshooting

| You see | Do this |
|---|---|
| `NOT CONNECTED: Confluence rejected the email or API token` | Check `CONFLUENCE_EMAIL` is your Atlassian login email and the token is pasted whole (no quotes, no spaces). Make a new token if unsure. |
| Connected but nothing found | That account can't see the space. Open the page in a browser with the same account. |
| `Server not running` in the page | Start it with `.\start.ps1` and use http://localhost:8000, not the file. |
| `running scripts is disabled` | Double-click `start.bat`, or run `powershell -ExecutionPolicy Bypass -File .\start.ps1`. |
| Copilot doesn't list the tools | Run `.\start.ps1` once (creates `.venv`). Then in `mcp.json` click **Restart**, and check **Output → MCP: knowledge-agent**. |
| "I couldn't find this in the provided sources." | Expected when no page covers the question. Try the page's own words, or ask about one project at a time. |
| A scanned PDF is rejected | It has no text layer. Export it with OCR, or upload the Word original. |
| Port 8000 busy | Set `PORT=8010` in `.env`. |

On macOS or Linux, use `python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt && .venv/bin/python server.py`. In `.vscode/mcp.json`, change `.venv/Scripts/python.exe` to `.venv/bin/python`.

## Limits

- Answers quote the pages rather than rewriting them, so the wording is the page's own.
- Search uses Confluence's own search, then re-ranks up to 8 pages per question (`MAX_PAGES`).
- Uploads are capped at 15 MB and 5 files per session. Scanned or password-protected PDFs aren't read.
