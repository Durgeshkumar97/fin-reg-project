"""Tool-calling agent without a framework: the LLM picks tools, we run them, and repeat.

Run: uv run python -m fin_reg_copilot.agent "Is a Balanced Hybrid Fund with 50% equity and 50% debt compliant?"
"""
import json
import sys

import litellm
from litellm import ModelResponse

from fin_reg_copilot import config, rag
from fin_reg_copilot.rules import RULES, check_allocation
from fin_reg_copilot.sources import status_label

MAX_STEPS = 6  # case #212 needs 5 calls; one step of margin (ADR-0016)

SYSTEM_PROMPT = """You answer questions about SEBI mutual fund regulations using tools.
- Use search_circulars for any question about what the circulars say.
- Use check_allocation to check whether an asset allocation is within a scheme category's limits.
  Never work out compliance yourself; report the tool's result, including each violation.
  If the tool reports missing values, say compliance cannot be determined and name the missing values.
- Answer only from tool results. If they do not contain the answer, say "I don't know based on the documents."
- Do not give investment advice or recommend specific funds.
- Cite sources like [file.pdf p.3].
- Search results are labelled with their status. Answer from them even if a source is RESCINDED;
  if sources disagree, follow the in-force one, and end with one sentence noting any rescinded source.
- If an in-force source says the same thing as a rescinded source, cite only the in-force source;
  if only a rescinded source has the answer, answer from it and cite it."""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_circulars",
            "description": "Search the SEBI mutual fund circulars and return the most relevant passages "
                           "with file name and page.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "What to search for"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_allocation",
            "description": "Check whether an asset allocation (percent of total assets) is within the "
                           "SEBI limits for a scheme category.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "enum": sorted(RULES)},
                    "equity": {"type": "number", "description": "Equity and equity related instruments, %"},
                    "debt": {"type": "number", "description": "Debt instruments, %"},
                },
                "required": ["category"],
            },
        },
    },
]


def run_tool(name, args):
    """Run one tool call; return (text for the LLM, retrieved chunks)."""
    if name == "search_circulars":
        chunks = rag.retrieve(args.get("query", ""))
        text = "\n\n".join(
            f"[{c['source']} {rag.page_label(c)} | {status_label(c['source'])}]\n{c['text']}"
            for c in chunks
        )
        return text, chunks
    if name == "check_allocation":
        allocation = {k: args[k] for k in ("equity", "debt") if k in args}
        return json.dumps(check_allocation(args.get("category", ""), allocation)), []
    return json.dumps({"error": f"Unknown tool '{name}'"}), []


def ask(question, max_steps=MAX_STEPS):
    """Answer a question with tools; return the answer, the tool trace and the number of LLM calls."""
    if not config.LLM_MODEL:
        raise RuntimeError("Set LLM_MODEL in .env")
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": question}]
    trace, sources = [], []
    for step in range(1, max_steps + 1):
        resp = litellm.completion(
            model=config.LLM_MODEL,
            messages=messages,
            tools=TOOLS,
            temperature=0,
            # LiteLLM's model map wrongly says this model doesn't support temperature (see rag.py).
            allowed_openai_params=["temperature"],
            num_retries=3,
        )
        assert isinstance(resp, ModelResponse)
        msg = resp.choices[0].message
        if not msg.tool_calls:
            return {"answer": msg.content, "trace": trace, "sources": sources, "llm_calls": step}

        # Append the message object unchanged: it carries Gemini's thought signatures,
        # which must be sent back with the tool results or the next call fails.
        messages.append(msg)
        for call in msg.tool_calls:
            try:
                args = json.loads(call.function.arguments or "{}")
                output, chunks = run_tool(call.function.name, args)
            except json.JSONDecodeError:
                args, output, chunks = {}, json.dumps({"error": "Arguments were not valid JSON"}), []
            sources.extend(chunks)
            trace.append({"tool": call.function.name, "args": args})
            messages.append({"role": "tool", "tool_call_id": call.id, "content": output})

    return {"answer": "I could not finish within the step limit.", "trace": trace,
            "sources": sources, "llm_calls": max_steps}


if __name__ == "__main__":
    result = ask(" ".join(sys.argv[1:]))
    print(result["answer"])
    print("\nTools:", json.dumps(result["trace"]))
    print("LLM calls:", result["llm_calls"])