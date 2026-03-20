import json
from typing import List, Dict, Any, Optional
from anthropic import Anthropic


# --- Mock research data loader --- #

def load_mock_research() -> Dict[str, Any]:
    """
    Load mock research data from a local JSON file.

    This lets us demonstrate Claude tool_use without calling real external APIs.
    In README/design_note, document that this is a mock web_search and how
    you would swap it for a real HTTP-based search or LinkedIn scraper.
    """
    try:
        with open("research_data.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        # If no file exists, just return an empty structure
        return {"candidates": {}}


def mock_web_search(query: str, mock_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Simple mock search: match on candidate full_name in the mock_data.
    """
    candidates_data = mock_data.get("candidates", {})
    # Naive matching: if a key is contained in the query, return its data
    for name_key, info in candidates_data.items():
        if name_key.lower() in query.lower():
            return info
    # Fallback: return empty result
    return {"results": [], "note": "No mock data found for query"}


# --- Claude tool schema for tool_use --- #

def get_tool_definitions() -> List[Dict[str, Any]]:
    """
    Return Claude tool definitions.

    We define a single tool: web_search(query: string)
    implemented as a mock that reads from local research_data.json.
    """
    return [
        {
            "name": "web_search",
            "description": (
                "Mock web search over pre-enriched candidate data. "
                "Used to simulate retrieving public information "
                "about Australian funds management candidates."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query, usually candidate name + employer."
                    }
                },
                "required": ["query"]
            },
        }
    ]


def handle_tool_call(
    name: str,
    arguments: Dict[str, Any],
    mock_data: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Dispatch tool calls from Claude to our local implementation.
    """
    if name == "web_search":
        query = arguments.get("query", "")
        return mock_web_search(query=query, mock_data=mock_data)

    # Unknown tool: return an error-like structure
    return {"error": f"Unknown tool: {name}"}


def run_research_agent(
    client: Anthropic,
    model_name: str,
    candidate: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Stage 1: research agent with tool_use.

    - Loads mock research data.
    - Exposes web_search tool to Claude.
    - Lets Claude call web_search to retrieve enriched info.
    - Returns a 'research bundle' JSON object summarising what it found.
    """
    from pipeline import build_research_system_prompt, build_research_user_prompt  # local import to avoid cycle

    mock_data = load_mock_research()
    system_prompt = build_research_system_prompt()
    user_prompt = build_research_user_prompt(candidate)

    tools = get_tool_definitions()

    # First call: allow the model to issue tool_use blocks
    first = client.messages.create(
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
        tools=tools,
    )

    tool_results_blocks = []
    # Collect tool_use blocks from the assistant response
    for block in first.content:
        if getattr(block, "type", None) == "tool_use":
            tool_name = block.name
            tool_args = block.input or {}
            result = handle_tool_call(
                name=tool_name,
                arguments=tool_args,
                mock_data=mock_data,
            )
            tool_results_blocks.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(result),
                }
            )

    # If model didn't call any tools, just treat the first response as research text
    if not tool_results_blocks:
        content_blocks = first.content
    else:
        # Second call: send back the assistant tool_use blocks + user tool_result blocks
        second = client.messages.create(
            model=model_name,
            max_tokens=1024,
            temperature=0.2,
            system=system_prompt,
            messages=[
                {
                    "role": "user",
                    "content": user_prompt,
                },
                {
                    "role": "assistant",
                    "content": first.content,  # includes tool_use
                },
                {
                    "role": "user",
                    "content": tool_results_blocks,  # tool_result with matching tool_use_id
                },
            ],
        )
        content_blocks = second.content

    # Extract first text block as research JSON (or JSON-like)
    first_text = None
    for block in content_blocks:
        text_val = getattr(block, "text", None)
        if text_val and isinstance(text_val, str) and text_val.strip():
            first_text = text_val
            break

    if not first_text:
        return {"note": "No research content produced by agent."}

    research_text = first_text.strip()
    try:
        return json.loads(research_text)
    except json.JSONDecodeError:
        return {"raw_text": research_text}
