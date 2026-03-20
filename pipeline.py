import json
from typing import List, Dict, Any

import pandas as pd
from anthropic import Anthropic, APIStatusError

from tools import run_research_agent  # at top of file, after imports



def load_candidates(csv_path: str) -> List[Dict[str, Any]]:
    """
    Load candidates from CSV into a list of dicts.
    """
    df = pd.read_csv(csv_path)
    # Normalise column names in case
    df.columns = [c.strip() for c in df.columns]
    records = df.to_dict(orient="records")
    return records


def build_system_prompt() -> str:
    """
    System prompt: PPP context + strict JSON schema + uncertainty rules.
    This runs in JSON mode, so the model must respond with a JSON object only.
    """
    return """
You are an AI assistant for Platinum Pacific Partners (PPP), a specialist executive search firm
focused on the Australian funds management industry. Your job is to take a single candidate row
from a CSV (name, current employer, current title, LinkedIn URL) and produce ONE JSON object
for that candidate that strictly follows the schema below.

You are generating structured briefings to help PPP consultants decide whether to call a candidate
for a Head of Distribution / National BDM role at a mid-tier Australian active asset manager
(AUM $5–20B, institutional and wholesale focus).

You MUST follow these rules:

1. STRICT JSON ONLY
   - Return a SINGLE JSON object only, no surrounding text, no comments.
   - The object must conform exactly to this structure (field names and types):

   {
     "candidate_id": "string  — e.g. candidate_1",
     "full_name": "string",
     "current_role": {
       "title": "string",
       "employer": "string",
       "tenure_years": "number  — decimal e.g. 2.5"
     },
     "career_narrative": "string  — 3 to 4 sentences",
     "experience_tags": ["string", "string", ...],
     "firm_aum_context": "string  — e.g. Mid-tier active manager, est. AUM $8B",
     "mobility_signal": {
       "score": "number  — integer 1 to 5",
       "rationale": "string  — 1 to 2 sentences"
     },
     "role_fit": {
       "role": "Head of Distribution / National BDM",
       "score": "number  — integer 1 to 10",
       "justification": "string  — 2 to 3 sentences"
     },
     "outreach_hook": "string  — 1 sentence only"
   }

2. UNCERTAINTY AND MISSING DATA
   - You are working from partial and imperfect inputs, similar to real executive search.
   - When you cannot verify a specific fact (e.g. exact AUM, exact tenure, size of team),
     DO NOT fabricate details. Instead:
       - Use qualitative language and clearly flag uncertainty, e.g.
         "Unable to verify AUM from public sources — estimated mid-tier based on firm type
         and Australian market context."
       - For tenure_years, give a conservative estimate if you infer approximate tenure from
         typical career patterns, but do NOT claim precise dates.
   - Your career_narrative and rationales should prefer phrases like:
       - "Based on typical career paths in Australian funds management distribution..."
       - "Unable to verify directly from public sources; inferred from role seniority and firm type..."
   - It is better to be explicit about what you cannot verify than to invent specifics.

3. ROLE CONTEXT (for role_fit and outreach_hook)
   - Role: Head of Distribution / National BDM.
   - Firm: mid-tier Australian active asset manager, AUM $5–20B, institutional and wholesale focus.
   - Ideal background:
       - 10+ years in Australian funds management distribution, sales, or investor relations.
       - Proven track record managing and growing relationships with institutional investors,
         platforms, and IFAs.
       - Deep networks across superannuation funds, family offices, and dealer groups.
       - Experience managing and developing a national sales team (3–8 direct reports).
       - Strong product knowledge across equities, fixed income, and/or alternatives.
       - Existing profile/brand in the Australian wholesale and institutional market.
   - When assigning role_fit.score (1–10), reason about:
       - Seniority and progression (BDM → senior BDM → Head of Distribution / Director).
       - Breadth of distribution channels.
       - Likely team leadership experience.
       - Plausible alignment to a $5–20B active manager.

4. EXPERIENCE TAGS
   - Provide 4–8 tags that are genuinely useful to a PPP consultant, e.g.:
       - "wholesale distribution", "institutional sales", "platform relationships",
         "IFA channel", "team leadership", "equities", "multi-asset", "alternatives",
         "capital raising", "superannuation", "family offices".

5. MOBILITY SIGNAL
   - mobility_signal.score: integer 1–5 where:
       - 1 = Unlikely to move now
       - 3 = Possible / neutral
       - 5 = Strongly likely to consider a move
   - mobility_signal.rationale:
       - 1–2 sentences referencing factors such as seniority, likely tenure in current role,
         typical move cycles (e.g. 3–5 years), and possible firm dynamics.
       - Explicitly mention uncertainty when you are inferring.

6. OUTREACH HOOK
   - One sentence a PPP consultant could use to open a call/email.
   - It should reference the candidate’s likely profile and the target role context, without
     pretending you know confidential details.
   - Example style:
       - "We are working with a mid-sized active manager looking to build out their national
         distribution leadership, and your background leading wholesale relationships in the
         Australian market looks highly relevant."

7. CANDIDATE ID
   - Use the candidate index provided in the input (e.g. candidate_1, candidate_2, etc.)
     exactly as given.

Return ONLY the JSON object, nothing else.
"""


def build_user_prompt(candidate: Dict[str, Any], candidate_index: int) -> str:
    """
    User prompt that injects the candidate row and explains the inputs.
    """
    return f"""
You will now receive a single candidate row from a CSV.

Use ONLY the information provided below plus your knowledge of typical patterns
in Australian funds management distribution careers. Do NOT invent specific
employers, dates, or confidential data. Where you are unsure, follow the
uncertainty rules in the system prompt.

Candidate index: candidate_{candidate_index}

CSV fields:
- full_name: {candidate.get('full_name', '').strip()}
- current_employer: {candidate.get('current_employer', '').strip()}
- current_title: {candidate.get('current_title', '').strip()}
- linkedin_url: {candidate.get('linkedin_url', '').strip()}

Your task:
- Produce one JSON object for this candidate conforming exactly to the schema
  described in the system prompt.
- Use the role context (Head of Distribution / National BDM at a mid-tier
  Australian active manager) when scoring role_fit and mobility_signal.
- Be explicit when you cannot verify details and avoid fabricating specifics.
"""

def build_research_system_prompt() -> str:
    """
    System prompt for the research agent that uses tools.

    It should focus on: using web_search to pull relevant info,
    summarising it into a compact 'research bundle' that will
    later be fed into the briefing generator.
    """
    return """
You are a research assistant for Platinum Pacific Partners (PPP),
a specialist executive search firm focused on Australian funds management.

Your job in this stage is to:
- Use the available tools (especially web_search) to gather *publicly verifiable*
  information about a single candidate.
- Summarise what you find into a compact JSON 'research bundle' including:
    - inferred seniority,
    - likely channels (institutional, wholesale, retail, platforms, IFAs),
    - firm type and rough AUM context (large-cap, mid-tier, boutique),
    - any signals relevant to mobility (recent role changes, promotions, etc.),
    - any other observations that would help a recruiter understand this profile.

Rules:
- Prefer factual, tool-supported statements over speculation.
- When tools do not return relevant data, say so explicitly in the research bundle.
- Do NOT fabricate specific AUM numbers or confidential details.
- This is a *research* stage only; do not generate the final PPP briefing schema here.
- Return either:
    - a JSON object representing the research bundle, or
    - a short JSON object with a 'raw_text' field if you cannot structure it perfectly.
"""


def build_research_user_prompt(candidate: Dict[str, Any]) -> str:
    """
    User prompt for the research agent.
    """
    return f"""
You will research the following candidate using the available tools.

Candidate:
- full_name: {candidate.get('full_name', '').strip()}
- current_employer: {candidate.get('current_employer', '').strip()}
- current_title: {candidate.get('current_title', '').strip()}
- linkedin_url: {candidate.get('linkedin_url', '').strip()}

Your tasks:
1. Use web_search with queries like "full_name + current_employer + funds management"
   to gather public context on this person and their firm.
2. Summarise what you find as a 'research bundle' JSON object with fields such as:
   - full_name
   - current_role_summary
   - firm_context
   - distribution_channels
   - inferred_seniority
   - inferred_mobility_signals
   - notes (list of short bullet-style strings)

If you cannot find much via tools, explicitly say so in the bundle.
"""



def call_claude_for_candidate(
    client: Anthropic,
    model_name: str,
    candidate: Dict[str, Any],
    candidate_index: int,
) -> Dict[str, Any]:
    """
    Call Claude (Haiku for dev, Sonnet for final) to generate JSON for a single candidate.
    We let the SDK decide the response shape and then extract the first text block.
    """
    system_prompt = build_system_prompt()
    user_prompt = build_user_prompt(candidate, candidate_index)

    try:
        message = client.messages.create(
            model=model_name,
            max_tokens=1024,
            temperature=0.2,
            system=system_prompt,
            messages=[
                {
                    "role": "user",
                    "content": user_prompt,
                }
            ],
            # NOTE: we are *not* passing response_format here; Haiku 4.5 can still
            # return JSON, but may not fully support the strict JSON mode flag yet.
        )
    except APIStatusError as e:
        raise RuntimeError(f"Anthropic API error for candidate_{candidate_index}: {e}") from e

    # message.content is a list of content blocks (e.g. TextBlock)
    content_blocks = message.content
    if not content_blocks:
        raise RuntimeError(f"No content returned for candidate_{candidate_index}.")

    # Find first text block with non-empty text
    first_text = None
    for block in content_blocks:
        # Newer SDK: block has .type and .text
        text_val = getattr(block, "text", None)
        if text_val and isinstance(text_val, str) and text_val.strip():
            first_text = text_val
            break

    if not first_text or not isinstance(first_text, str):
        raise RuntimeError(
            f"No usable text content found for candidate_{candidate_index}. "
            f"Raw content blocks: {content_blocks}"
        )

    json_text = first_text.strip()

    # Strip Markdown ``` fences if present
    if json_text.startswith("```"):
        lines = json_text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        json_text = "\n".join(lines).strip()

    try:
        obj = json.loads(json_text)
    except json.JSONDecodeError as e:
        raise RuntimeError(
            f"Failed to parse JSON for candidate_{candidate_index}: {e}\nRaw text:\n{json_text}"
        ) from e

    return obj



def run_pipeline(input_csv_path: str, model_name: str, api_key: str) -> Dict[str, Any]:
    """
    Orchestrate the end-to-end pipeline:
      - Load candidates.csv
      - For each candidate, call Claude to get a JSON object
      - Aggregate into {"candidates": [ ... ]}
    """
    client = Anthropic(api_key=api_key)

    candidates = load_candidates(input_csv_path)
    output_candidates: List[Dict[str, Any]] = []

    for idx, candidate in enumerate(candidates, start=1):
        # Stage 1: research (tool_use)
        research_bundle = run_research_agent(
            client=client,
            model_name=model_name,
            candidate=candidate,
        )

        # Stage 2: briefing generation (for now, we ignore research_bundle
        # in the prompt; we'll wire it in properly in the next step).
        obj = call_claude_for_candidate(
            client=client,
            model_name=model_name,
            candidate=candidate,
            candidate_index=idx,
        )

        # Ensure candidate_id is present and matches candidate_{idx}
        if "candidate_id" not in obj:
            obj["candidate_id"] = f"candidate_{idx}"

        # Optionally, you could attach a debug field (not for PPP) to inspect:
        # obj["_debug_research"] = research_bundle

        output_candidates.append(obj)

    return {"candidates": output_candidates}
