# Agentic RFP Evaluation and Supplier Ranking

A Streamlit application that reads supplier RFP proposals (PDF), uses an LLM
to score each one independently against configurable criteria, then applies
deterministic Python business rules to benchmark, rank, and explain the
results.

> **Design principle:** the LLM may judge proposal *content*. It never
> performs the final arithmetic, peer benchmarking, tie-breaks, or ranking —
> that is 100% deterministic Python, so the same validated inputs always
> produce the same leaderboard.

---

## 1. Architecture

```
Streamlit UI  →  Orchestrator Agent
                     │
                     ├─ 1. Load active criteria (SQLite, fresh every run)
                     ├─ 2. Document Tool        → extract text from each PDF (PyMuPDF)
                     ├─ 3. Evaluation Agent      → LLM scores one supplier, JSON only (Gemini)
                     ├─ 4. Validation Tool        → parse / normalize / clip (Pydantic)
                     ├─ 5. Ranking Tool            → weighted score, benchmark, PPI, tie-breaks
                     └─ 6. Persist                 → SQLite, one RFP_RUN_ID per batch
```

| Component | File | Responsibility |
|---|---|---|
| Orchestrator Agent | `agents/orchestrator.py` | Sequences every tool call in the required order |
| Document Tool | `agents/document_tool.py` | Extracts clean text from an uploaded PDF |
| Evaluation Agent | `agents/evaluation_agent.py` | Builds the prompt, calls Gemini with JSON-mode output |
| Validation Tool | `agents/validation_tool.py` | Pydantic schema check, clipping, defaulting, warnings |
| Ranking Tool | `agents/ranking_tool.py` | All formulas: absolute score, benchmark, gap, relative %, PPI, tie-breaks |
| Database layer | `db/database.py`, `db/schema.sql` | All SQLite reads/writes |
| UI | `app.py` | Five Streamlit screens (Criteria, Supplier Input, Leaderboard, Detailed Scorecard, Run Details) |

## 2. Setup

```bash
# 1. Create and activate a virtual environment (recommended)
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Create the SQLite database and seed the five default criteria
python db/seed.py

# 4. Set your Gemini API key
cp .env.example .env
# then edit .env and paste your key

# 5. (Optional) regenerate the four synthetic supplier PDFs
python data/generate_sample_pdfs.py

# 6. Run the app
streamlit run app.py
```

### Deploying to Streamlit Community Cloud

1. Push this repository to GitHub (the `.gitignore` already excludes your
   local `.env`, `secrets.toml`, and the SQLite file).
2. Create a new app on Streamlit Community Cloud pointing at `app.py`.
3. Under **App settings → Secrets**, paste the contents of
   `.streamlit/secrets.toml.example` with your real key filled in.
4. Deploy. The app calls `db.database.init_db()` and
   `seed_default_criteria()` on startup, so the database and default
   criteria are created automatically on first boot.

## 3. Formulas

All formulas are implemented in `agents/ranking_tool.py`, unit-testable in
isolation from the LLM.

| Formula | Definition |
|---|---|
| Absolute weighted score | `Σ (criterion_score / max_score) × weight × 100` across all active criteria |
| Criterion benchmark | Highest **valid** score observed for that criterion across all suppliers in the batch |
| Criterion gap | `supplier_score − benchmark` (0 for the benchmark leader, ≤ 0 otherwise) |
| Relative performance % | `(supplier_score / benchmark) × 100`; defined as **0%** if the benchmark itself is 0, to avoid division by zero |
| Peer Performance Index (PPI) | Weighted average of every criterion's relative performance %: `Σ (relative_pct × weight)` |

### Tie-break order (mandatory, applied via one stable sort)

1. Higher PPI
2. Earlier submission date
3. Higher historical experience rating
4. Supplier name, ascending (A→Z)

Ranks are assigned 1, 2, 3... only after this stable sort — see
`ranking_tool.rank_suppliers()`.

## 4. Validation rules

`agents/validation_tool.py` guarantees the Ranking Tool only ever sees safe,
complete input:

- If the LLM's raw output isn't pure JSON (e.g. wrapped in markdown fences),
  the tool attempts to recover the embedded JSON object and logs a warning.
- If parsing fails entirely, the supplier gets an empty scorecard (all
  criteria default to 0) rather than crashing the batch.
- Any criterion score outside `[0, max_score]` is clipped to the nearest
  valid bound, with a warning naming the criterion and supplier.
- Any active criterion the LLM didn't return is filled in with score 0 and
  a warning — every supplier always ends up with exactly one entry per
  active criterion.
- Unknown or duplicate `criterion_id` values from the LLM are dropped with
  a warning rather than silently accepted.

## 5. Synthetic test data

Four fictional supplier proposals for the same synthetic RFP (a mid-size
manufacturer replacing its plant maintenance scheduling system) live in
`data/sample_pdfs/`, generated by `data/generate_sample_pdfs.py`:

| Supplier | Intentional profile |
|---|---|
| Apex Systems | Strong technical design and security; highest price; moderate schedule |
| BrightPath Tech | Lowest price, fastest timeline; weak compliance detail, limited experience |
| NexaWorks | Balanced; strongest implementation plan and support model |
| Orbit Digital | Strong experience/references; vague integration plan; medium pricing |

No real supplier, customer, or confidential data is used anywhere in this
project.

## 6. Sample run and validation/error case

`sample_output/generate_sample_run.py` runs the full deterministic pipeline
(Document Tool → Validation Tool → Ranking Tool → Persist) against
hand-written mock LLM outputs — useful for testing and demonstration
without spending API credits. It deliberately makes **Orbit Digital's**
mock output malformed to exercise the Validation Tool:

- wrapped in ` ```json ` markdown fences instead of pure JSON,
- missing the "Implementation Plan" criterion entirely,
- and returning a Security & Compliance score of 15 against a max of 10.

Running it produces exactly three warnings (JSON recovered from
surrounding text, score clipped to 10, missing criterion defaulted to 0)
and still completes the run — see `sample_output/sample_run.json` for the
full exported result and `sample_output/generate_sample_run.py`'s printed
output for the warnings and final leaderboard. This doubles as the
"successful run + validation/error case" demonstration referenced in the
submission checklist; the same behavior is visible live in the app's
**Run Details** screen whenever a real LLM call returns malformed JSON.

To regenerate it:

```bash
python sample_output/generate_sample_run.py
```

## 7. Assumptions

- Criteria weights are stored as fractions (e.g. `0.30` for 30%) and must
  sum to 1.0 across **active** criteria; the Criteria screen and the
  Orchestrator both block an evaluation run otherwise.
- `max_score` is configurable per criterion (default 10) so criteria can
  use different scales if needed.
- Submission date and historical experience rating are entered by the user
  at upload time (not extracted from the PDF) since they are procurement
  metadata, not proposal content.
- The Evaluation Agent truncates any single proposal to ~20,000 characters
  before prompting, to stay within a reasonable context window; this is
  logged as a note appended to the prompt so the LLM knows the text may be
  incomplete.
- One `RFP_RUN_ID` (a UUID) covers an entire batch of suppliers evaluated
  together; results are always ranked relative to their own batch, not
  across historical runs.

## 8. Screenshots

Add screenshots of each screen (Criteria, Supplier Input, Leaderboard,
Detailed Scorecard, Run Details) here once you've deployed and run the app
against your own Gemini key — e.g. as `docs/screenshot_leaderboard.png`
linked below:

```markdown
![Leaderboard](docs/screenshot_leaderboard.png)
```

## 9. Folder structure

```
rfp_evaluation/
├── app.py                          # Streamlit UI (5 screens)
├── requirements.txt
├── .env.example
├── .streamlit/secrets.toml.example
├── db/
│   ├── schema.sql                  # SQLite DDL
│   ├── database.py                 # All DB access
│   └── seed.py                     # Standalone create/seed script
├── agents/
│   ├── orchestrator.py             # Sequences the workflow
│   ├── document_tool.py            # PDF text extraction
│   ├── evaluation_agent.py         # LLM prompt + call (Gemini)
│   ├── validation_tool.py          # Pydantic schema + normalization
│   └── ranking_tool.py             # Deterministic scoring/ranking
├── data/
│   ├── generate_sample_pdfs.py     # Builds the 4 synthetic supplier PDFs
│   └── sample_pdfs/                # The 4 generated PDFs
└── sample_output/
    ├── generate_sample_run.py      # Mock-LLM demo run (no API key needed)
    └── sample_run.json             # Sample exported JSON for one completed run
```
