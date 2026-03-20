# PPP Candidate Briefing Agent

Claude-powered AI agent that turns a CSV of Australian funds management candidates into structured JSON briefings for Platinum Pacific Partners (PPP).

The agent is designed around PPP's real workflow: starting from partial candidate data and producing a recruiter-ready briefing with clear uncertainty handling.

***

## 1. What this does

Given a `candidates.csv` file with:

- `full_name`
- `current_employer`
- `current_title`
- `linkedin_url`

the agent produces an `output.json` file with:

- One object per candidate under `{"candidates": [...]}`.
- Each object strictly following PPP's schema:
  - `candidate_id`
  - `full_name`
  - `current_role` (title, employer, tenure_years)
  - `career_narrative`
  - `experience_tags`
  - `firm_aum_context`
  - `mobility_signal` (score, rationale)
  - `role_fit` (role, score, justification)
  - `outreach_hook`

The briefings are written for a **Head of Distribution / National BDM** mandate at a mid-tier Australian active manager (AUM $5–20B, institutional and wholesale focus).

***

## 2. Setup

### 2.1. Environment

This project assumes Python 3.10+.

Example using conda:

```bash
conda create -n ppp_env python=3.11
conda activate ppp_env
pip install -r requirements.txt
```

### 2.2. Configuration

Copy `.env.example` to `.env` and set your Anthropic key and models:

```bash
cp .env.example .env
```

In `.env`:

```env
ANTHROPIC_API_KEY=your_real_key_here
ANTHROPIC_MODEL_DEV=claude-haiku-4-5-20251001
ANTHROPIC_MODEL_FINAL=claude-sonnet-4-5-20250929
```

- `ANTHROPIC_MODEL_DEV`: used by default (Haiku 4.5 – fast, cheap).
- `ANTHROPIC_MODEL_FINAL`: used when you pass `--use-final-model` (Sonnet 4.5 – higher quality).

### 2.3. Dependencies

```bash
pip install -r requirements.txt
```

***

## 3. How to run

### 3.1. Input CSV

The project expects a `candidates.csv` in the repo root. For this submission I use 8 candidates (5 from the brief + 3 additional real profiles):

```csv
full_name,current_employer,current_title,linkedin_url
Andrew Swan,Pendal Group,Head of Distribution,linkedin.com/in/search
Cathy Hales,Perpetual Limited,Head of Retail Sales,linkedin.com/in/search
Jason Ennis,Fidelity International,Director, Inst. Sales,linkedin.com/in/search
Deborah Southon,Challenger Limited,Head of Distribution,linkedin.com/in/search
Nikki Thomas,Magellan Financial,Senior BDM Wholesale,linkedin.com/in/search
Damian Casey,Woodbridge Capital,Head of Distribution,linkedin.com/in/damian-casey-00a27140
Chris Inifer,Alexander Funds Management,Head of Distribution & Marketing,linkedin.com/in/chrisinifer
Michael Rockliff,Antipodes,Distribution Director,linkedin.com/in/michaelrockliff
```

PPP's evaluation will still use the provided 5 candidates; the extra 3 make the agent closer to a real short-list workflow.

### 3.2. Basic CLI usage

Development run (Haiku):

```bash
python run.py candidates.csv
```

This will:

- Read `candidates.csv`.
- Run the two-stage agent over each candidate.
- Write `output.json` to the project root.

Final run (Sonnet):

```bash
python run.py candidates.csv --use-final-model
```

Override the output path if needed:

```bash
python run.py candidates.csv --output output.json
```

***

## 4. Architecture overview

The agent has a **two-stage architecture**, following PPP's recommendation to combine tool_use with structured output.

### 4.1. Stage 1 – Research agent (tool_use)

**Files:** `tools.py`, `pipeline.py`

- Entry: `run_research_agent(...)`.
- Uses the Claude Messages API with a `web_search` tool definition.
- `web_search` is implemented as a **mock tool** backed by `research_data.json`:
  - Simulates retrieving public context about a candidate and their firm.
  - Returns data such as firm type (large-cap, mid-tier), distribution channels (institutional, wholesale, retail, platforms), and AUM notes.
- Flow:
  1. First Claude call:
     - System: research agent instructions.
     - User: candidate row (name, employer, title, LinkedIn URL).
     - Tools: `web_search`.
     - Model may emit one or more `tool_use` blocks.
  2. Python handles each `tool_use`:
     - Runs `handle_tool_call` → `mock_web_search` against `research_data.json`.
     - Sends results back as `tool_result` blocks in a follow-up user message.
  3. Second Claude call:
     - Model sees its own `tool_use` plus the `tool_result` data.
     - Returns a "research bundle" (JSON or JSON-like text) summarising what it found.

This stage demonstrates **tool_use** while keeping the assessment deterministic and free of external HTTP/API dependencies.

### 4.2. Stage 2 – Briefing generator (structured JSON)

**File:** `pipeline.py`

- Entry: `call_claude_for_candidate(...)`.
- Uses the Messages API to generate one JSON object per candidate.
- Prompt includes:
  - PPP context (specialist executive search focused on Australian funds management).
  - Target role spec from Appendix B (Head of Distribution / National BDM at a mid-tier AUM $5–20B manager).
  - Strict schema instructions (field names, types, narrative lengths).
  - Strong uncertainty rules:
    - Do not fabricate AUM numbers, exact tenure, or confidential details.
    - Prefer language like "unable to verify from public sources" and "based on typical career progression".
- Output:
  - A Python dict parsed from the model's JSON text.
  - The pipeline enforces that each object contains a `candidate_id` and conforms to the schema.

***

## 5. Known limitations

- **Mock web_search**
  - `web_search` reads from `research_data.json`, not the live web or LinkedIn APIs.
  - This is intentional for the assessment: deterministic, cheap, and easy to run/review on any machine.
  - `design_note.md` explains how to swap this for a real search/LinkedIn integration.

- **Approximate tenure and AUM**
  - `tenure_years` uses conservative inferred values (e.g. 3.5) based on typical 3–5 year role durations rather than scraped dates.
  - `firm_aum_context` is qualitative ("well above mid-tier range", "unable to verify exact AUM; estimated mid-tier") and does not invent specific AUM figures.

- **Single generation step per candidate**
  - There is a single JSON generation call per candidate rather than a multi-call refinement loop.
  - With more time, I would add a validation/refinement agent to post-process and sanity-check the JSON before writing `output.json`.

***

## 6. What I would build next

With more time or once integrated into PPP's environment, I would prioritise:

1. **Real web search / LinkedIn enrichment**
   - Replace the mock `web_search` with a search API integration for firm-level context and news, and a LinkedIn/company-data integration for role history and tenure.
   - Feed structured profile data (roles, dates, team size, markets) into the research bundle.

2. **RAG over PPP's internal data**
   - Index historical mandates, placements, and past briefings.
   - Use retrieval-augmented generation to calibrate mobility scores, enrich outreach hooks, and suggest lookalike profiles from PPP's CRM.

3. **CRM and workflow integration**
   - Adapter to push briefings directly into PPP's CRM (e.g. Bullhorn, JobAdder, Salesforce).
   - Simple internal UI: upload CSV, monitor progress per candidate, preview briefings in a card/table view.
   - Basic analytics on time saved per batch and distribution of scores by mandate.

4. **Quality and risk checks**
   - A "sanity check" agent that flags potential hallucinations (over-precise numbers) and missing or low-confidence fields before briefings reach consultants.

***

## 7. Files

| File | Purpose |
|---|---|
| `run.py` | CLI entry point (`python run.py candidates.csv`) |
| `pipeline.py` | Orchestrates research + generation, enforces schema |
| `tools.py` | Tool definitions (`web_search`) and research agent logic |
| `research_data.json` | Local mock data backing `web_search` |
| `candidates.csv` | Input candidates (5 from brief + 3 additional real profiles) |
| `output.json` | Example JSON output generated by running the agent |
| `requirements.txt` | Python dependencies |
| `README.md` | This file |
| `design_note.md` | Architecture choices, trade-offs, and next-step ideas for PPP |

# PPP-internship
PPP-internship
