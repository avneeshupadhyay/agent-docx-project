# Autonomous Document Agent

A FastAPI service that takes a natural-language business request, autonomously plans a
document structure, drafts each section with Gemini, **reviews its own draft against the
original request**, patches any gaps it finds, and returns a polished `.docx` file.

Built for the **Python AI Engineer — Autonomous Agents — 60-Minute Build Challenge**.

---

## Quick Start

```bash
git clone https://github.com/avneeshupadhyay/agent-docx-project.git
cd agent-docx-project
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env            # then add your free Gemini API key
uvicorn app:app --reload --port 8000
```

Get a **free** Gemini API key at https://aistudio.google.com/app/apikey.

Run the two required test cases against the running server:

```bash
python test_client.py
```

Or call it directly:

```bash
curl -X POST http://127.0.0.1:8000/agent \
  -H "Content-Type: application/json" \
  -d '{"request": "Create a project proposal for migrating our RAG chatbot from FAISS to a managed vector DB."}'
```

The response includes a `download_path` — fetch the generated file with:

```bash
curl -O -J http://127.0.0.1:8000/agent/download/<filename>.docx
```

Interactive API docs: `http://127.0.0.1:8000/docs`

---

## Architecture

```
POST /agent
     │
     ▼
┌─────────────┐   1. PLAN     Gemini decides doc_type + a 4-7 step
│  agent.py   │ ─────────────  plan (one step = one section), plus any
│             │                assumptions it had to make.
│             │
│             │   2. EXECUTE  Each step is expanded into full section
│             │ ─────────────  content via its own Gemini call.
│             │
│             │   3. REFLECT  Agent re-reads the full draft against the
│             │ ─────────────  original request and flags gaps.
│             │
│             │   4. REVISE   If gaps found, only the relevant sections
│             │ ─────────────  are rewritten to close them.
└─────────────┘
     │
     ▼
┌─────────────┐   5. RENDER   python-docx builds a titled, styled Word
│  docgen.py  │ ─────────────  document: title page, source request,
└─────────────┘                assumptions, then each section as a
                                proper heading + formatted body.
```

### File responsibilities and data flow

| File | Responsibility | Imports |
|---|---|---|
| `models.py` | Pydantic schemas shared by every stage (typed contracts, no logic) | — |
| `llm_client.py` | Sole gateway to Gemini: retry with backoff, defensive JSON parsing | — |
| `agent.py` | Core pipeline: `plan()` → `execute()` → `reflect()` → `revise()` | `models.py`, `llm_client.py` |
| `docgen.py` | Renders the finished plan + sections into a `.docx` with `python-docx` | `models.py` |
| `app.py` | FastAPI layer: validates input, orchestrates the pipeline, maps errors to HTTP status codes | `agent.py`, `docgen.py`, `models.py` |
| `test_client.py` | External HTTP client exercising both required test cases against the running server | `requests` only |

`docgen.py` never imports `llm_client.py` and never calls Gemini — document rendering is
pure Python and fully testable offline, which is how it was built and verified before any
API key was involved.

---

## Mandatory Engineering Improvement: Reflection / Self-Check

**What it does:** after drafting, the agent makes one more Gemini call that compares the
full assembled draft against the *original* user request and returns
`{is_complete, missing_points, notes}`. If `is_complete` is `false`, a targeted revision
pass rewrites only the affected sections — it doesn't regenerate the whole document.

**Why this over the alternatives:** RAG and conversation memory don't fit a stateless
single-shot document generator. Tool calling has no external system to call in this scope.
Reflection directly attacks the most common failure mode of drafting each section with an
independent LLM call: the model has no shared memory across sections, so it can produce
content that reads fine section-by-section but silently contradicts itself end to end.

**Real evidence, not a simulated example:** on a genuine test run, the first draft of a
complex/ambiguous request produced **four different budget figures across four different
sections** ($65,000 / $45,000 / $45,000 / $95,000, all describing the same project).
Reflection caught it automatically:

```json
{
  "is_complete": false,
  "missing_points": [
    "Inconsistent budget figures: The Executive Summary states $65,000, the Business Case states $45,000, the Roadmap states $45,000, and the Resource section states $95,000.",
    "Lack of clarity on document type: The document oscillates between a high-level proposal and a technical specification without a clear, unified purpose."
  ],
  "notes": "The draft contains significant internal contradictions regarding the project budget, which must be reconciled before presentation to stakeholders."
}
```

`revise()` then ran automatically and reconciled the figures to a consistent total.

On a second real run, reflection also caught **hallucinated specifics** — a meeting-minutes
draft that invented deadlines contradicting the stated meeting date, and technical numbers
(latency figures, costs) not present in the original request. Both are exactly the class of
error a human skimming a generated document would likely miss.

---

## Test Cases

`test_client.py` exercises both required cases against a running server:

- **Standard:** meeting minutes for a weekly engineering standup with named attendees and
  specific technical topics — clear, well-specified, single obvious document type.
- **Complex:** a deliberately ambiguous request (unclear document type, missing budget and
  timeline, "just make something reasonable") that forces the planner to choose a document
  type itself, record explicit assumptions, and gives reflection real inconsistencies to catch.

---

## Design Tradeoffs

**Autonomous planning vs. deterministic workflow** — the plan is fully LLM-generated per
request rather than pinned to fixed templates, so the agent decides document type and
section count itself. This maximizes flexibility and is what makes the complex test case
demonstrate genuine autonomy, at the cost of run-to-run plan-shape variance. A production
system handling a fixed catalog of document types would likely pin templates per type and
use the LLM only for content generation within fixed sections — trading autonomy for
reproducibility.

**Reflection depth vs. cost** — reflection runs a single pass per request. In testing, this
reliably caught large, headline-level contradictions (four different totals for the same
budget), but one specific run showed a smaller contradiction survive the revision pass (a
contingency-fund figure that differed between two sections). A stricter implementation
could loop reflection until `is_complete` is `true` or a max-iteration cap, or add a
narrower numeric-consistency check — at the cost of more API calls and latency per request.
One pass was chosen as a reasonable balance for this assignment's scope.

**Simplicity vs. extensibility** — each pipeline stage is a plain typed function, not a
graph framework like LangGraph. Correct for a single linear pipeline; a system needing
branching, parallel section generation, or per-node retry policies would likely justify a
state-machine framework instead.

---

## Debugging Notes

**Issue 1 — Gemini free-tier daily quota.** During development, per-project daily quotas
on some models (`gemini-2.5-flash-lite`, `gemini-2.5-flash`) were capped far lower than
Google's advertised headline numbers (as low as 20 requests/day on this project). This was
diagnosed via the `429` responses surfaced through `llm_client.py`'s retry logic, and
confirmed against Google AI Studio's live rate-limit dashboard per model.
**Fix:** `llm_client.py` wraps every Gemini call in retry-with-backoff, and every calling
function in `agent.py` catches `LLMUnavailableError` and falls back to deterministic,
non-LLM content instead of failing the whole request — a quota failure degrades a single
section rather than crashing the API call. Switching `GEMINI_MODEL` to a model with
separate, unused quota (`gemini-3.1-flash-lite`) resolved the constraint for full testing.

**Issue 2 — Gemini wrapping JSON in markdown fences.** Despite explicit "no markdown
fences" instructions, Gemini occasionally wrapped `plan()`/`reflect()` JSON responses in
` ```json ... ``` `, breaking a direct `json.loads()`.
**Fix:** `llm_client._strip_code_fences()` strips leading/trailing fences before parsing,
with a regex fallback that extracts the first `{...}`/`[...]` block if a straight parse
still fails.

**Issue 3 — Gemini re-emitting section headings and markdown bold inside drafted body
text**, despite the prompt instructing otherwise.
**Fix:** `agent._clean_section_body()` strips a redundant leading heading line and converts
`**bold**` markdown into plain text before the content reaches `docgen.py`, since the
renderer builds real Word paragraphs, not markdown.

---

## Known Limitations / Next Steps

- No persistence layer — generated files live on local disk (`generated_docs/`)
- No auth on the download endpoint
- Reflection runs a single pass; could loop until `is_complete` or a max-iteration cap for
  stricter consistency guarantees (see Tradeoffs above)
- `google-generativeai` (used here) is deprecated in favor of `google-genai`; a future
  iteration would migrate to the new SDK

---

## Tech Stack

Python · FastAPI · Pydantic · python-docx · Google Gemini API (`google-generativeai`) ·
uvicorn

---

## Author

Avneesh Upadhyay — [github.com/avneeshupadhyay](https://github.com/avneeshupadhyay)
