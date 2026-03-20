# Design Note – PPP Candidate Briefing Agent

Author: Shaurya V Sharma
Role: AI & Automation Intern assessment

***

## 1. Architecture choices and why

### 1.1. Two-stage agent: research → briefing

I designed the system as a two-stage agent:

**Stage 1 – Research agent**

- Purpose: simulate "turning a name + role into context" by calling a `web_search` tool, similar to how a human researcher would start with Google/LinkedIn.
- Implementation:
  - Claude is invoked with:
    - A research-oriented system prompt tailored to Australian funds management distribution.
    - The candidate row (name, employer, title, LinkedIn URL).
    - A `web_search` tool definition.
  - `web_search` is implemented as a mock tool over `research_data.json`, keyed by candidate name:
    - Returns firm-level hints (large-cap vs mid-tier, channels, AUM note).
    - Returns basic candidate-level hints where available.
  - The model can emit `tool_use` blocks; Python:
    - Executes these via `handle_tool_call` → `mock_web_search`.
    - Sends back `tool_result` blocks with JSON outputs.
  - A second Claude call receives its own `tool_use` plus the `tool_result` and writes a "research bundle" (JSON or JSON-like text).
- Rationale:
  - Mirrors PPP's real process of enriching an initial name/role via public research before writing a briefing.
  - Satisfies the hard requirement to use at least one Claude tool while keeping runtime predictable and inexpensive.
  - Creates a clean extension point for a real search/LinkedIn integration.

**Stage 2 – Briefing generator**

- Purpose: transform the candidate row (and research context) into PPP's structured JSON briefing.
- Implementation:
  - Claude is called with:
    - PPP context as a specialist executive search firm in Australian funds management.
    - The target role spec from Appendix B (Head of Distribution / National BDM at a mid-tier $5–20B active manager).
    - A strict schema description: field names, nested structure, types, and narrative length constraints.
    - Clear uncertainty rules:
      - Do not fabricate AUM or exact tenure.
      - Prefer "unable to verify from public sources" and "based on typical career progression" when inferring.
  - The model returns a single JSON object per candidate; Python strips any code fences and parses/stores it.
- Rationale:
  - Separates "gather signals" (Stage 1) from "reason + format" (Stage 2).
  - Aligns with PPP's suggestion to use tool_use and structured output together rather than one giant prompt.

### 1.2. Mock tools vs live HTTP

I chose a **mock `web_search`** instead of a live HTTP integration:

- `research_data.json` holds simple structured hints keyed by candidate name (e.g. "Pendal Group – large listed manager; AUM well above mid-tier range; channels: institutional + wholesale").
- The research agent calls `web_search` with queries like "Andrew Swan Pendal Group funds management", and the tool returns the corresponding hints if available.

Why mock?

- For the assessment:
  - Deterministic behaviour across machines and reviewers.
  - No extra external API keys besides Anthropic.
  - Fast and cheap to run repeatedly.
- Architecturally:
  - Shows the full tool_use loop (tool definition, tool_use blocks, tool_result blocks, second message).
  - Makes it straightforward to swap in a real implementation later.

In a production PPP deployment, this layer would be replaced with:

- A web search API for firm descriptions, approximate AUM ranges, and recent news.
- A compliant LinkedIn/company-data integration for role history, dates, and promotions.

### 1.3. Schema and uncertainty discipline

PPP explicitly care that the agent:

- Adheres strictly to their JSON schema.
- Handles uncertainty gracefully instead of fabricating details.

To reflect this, the Stage 2 prompt:

- Encodes the exact schema from the brief, including:
  - Nested objects (`current_role`, `mobility_signal`, `role_fit`).
  - Types (numbers vs strings, integer ranges).
  - Narrative lengths (3–4 sentences, 1–2 sentences, single-sentence hook).
- Reinforces uncertainty rules:
  - Avoid exact AUM numbers; use qualitative descriptions instead.
  - Keep `tenure_years` conservative, inferred from typical 3–5 year cycles per role.
  - Prefer explicit language about what cannot be verified ("unable to verify from public sources", "inferred from role seniority and firm type").
- Integrates the role context:
  - Mid-tier AUM $5–20B.
  - Institutional + wholesale focus (superannuation funds, platforms, IFAs, family offices).
  - Expected seniority: 10+ years, team leadership, multi-asset product knowledge.

The resulting JSON briefings:

- Are immediately usable by a PPP consultant.
- Make clear distinctions between verified context (firm type, typical channels) and inferred patterns (likely tenure, exact AUM, team size).

***

## 2. What I would do differently with more time

If I had more time or access to additional systems, I would evolve the agent in three main directions.

### 2.1. Real web and LinkedIn enrichment

Replace `research_data.json` with:

- A search API integration:
  - Pull descriptions of asset managers, rough AUM brackets, and product focus.
  - Surface recent news (ownership changes, mergers, major inflows/outflows).
- A compliant LinkedIn/company-data integration:
  - Extract titles, employers, dates, and promotions.
  - Compute tenure per role accurately.
  - Detect promotions vs sideways moves, and identify common move cycles per candidate.

The research bundle would then include:

- Confirmed tenure ranges.
- Product coverage (equities, fixed income, alternatives).
- Evidence of team size and leadership scope.
- Signals like layoffs, restructures, or strategy pivots that might affect mobility.

### 2.2. RAG over PPP's internal knowledge

Introduce a retrieval layer over PPP's own data:

- Past mandates and placements.
- Historical candidate briefings.
- Outreach notes and conversion outcomes.

Use this to:

- Calibrate mobility scores by comparing a new candidate's career pattern to those who have moved successfully in similar situations.
- Enrich outreach hooks by reusing language that has worked for similar candidates in past searches.
- Suggest "lookalike" candidates: when one candidate is a strong fit, surface a handful of similar profiles from PPP's database.

This would upgrade the agent from a "smart template" into a system that leverages PPP's collective experience.

### 2.3. Workflow and CRM integration

Embed the agent into PPP's day-to-day processes:

- Wrap the CLI in a small service:
  - REST endpoint to upload a CSV and return JSON.
  - Web UI for consultants to drag-and-drop a CSV and see progress per candidate.
- CRM integration:
  - Map JSON fields to CRM entities (candidate records, mandates, notes).
  - Automatically tag candidates by role_fit score, mobility, and search assignment.
- Validation and analytics:
  - Add a secondary agent that checks JSON for score outliers and missing fields before saving.
  - Basic metrics: time saved per search vs manual briefing, and distribution of mobility and role_fit scores by mandate and outcome.

***

## 3. One additional automation I would build for PPP

If I joined PPP, the first additional automation I would build is a **live "mandate radar"** for distribution candidates.

### 3.1. Concept

The radar would continuously answer: *"Which candidates are most actionable for our current distribution mandates this week?"*

Inputs:

- PPP's CRM data (existing candidates, mandates, placements).
- The candidate briefing agent from this task.
- A periodic feed of public moves (LinkedIn updates, press releases, web news).

Process (running nightly or weekly):

- Refresh briefings for shortlisted candidates.
- Detect:
  - Title changes (e.g. BDM → Head of Distribution).
  - Firm moves (large-cap → mid-tier, boutique → larger platform).
  - Public signals of change (firm acquisitions, strategy shifts, restructures).

Outputs:

- For each active distribution mandate:
  - A ranked shortlist of candidates whose mobility and role_fit have increased since last refresh.
  - Suggested outreach hooks incorporating recent context (e.g. "given the recent ownership change at X…").
- For consultants:
  - A simple dashboard showing "who to call this week" per mandate.

### 3.2. Why this is valuable

- Executive search is as much about **timing** as it is about matching.
- PPP already has strong relationships and domain knowledge; the opportunity is:
  - Prioritising effort to where timing and fit intersect.
  - Catching "micro-windows" when a candidate becomes significantly more open to a move (post-restructure, after a change in leadership, etc.).
- The radar builds directly on the architecture in this assessment:
  - Same schema and uncertainty discipline.
  - Same tool_use pattern, extended with real web/LinkedIn signals.
  - Integrated tightly with PPP's CRM and consultant workflows.

This would turn the candidate briefing agent into an always-on system that keeps PPP ahead of the market on distribution talent rather than just generating one-off reports.
