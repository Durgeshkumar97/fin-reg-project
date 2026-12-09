"""The same agent as agent.py, built with LangChain's prebuilt create_agent.

Reuses agent.py's prompt, tool schemas and tool functions; LangChain supplies the agent loop,
and ModelCallLimitMiddleware enforces the same step limit.

Run: uv run python -m fin_reg_copilot.agent_langchain "Is arbitrage permitted in a Balanced Hybrid Fund?"
"""
import json
import sys
from functools import lru_cache

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import StructuredTool
from langchain_litellm import ChatLiteLLM

from fin_reg_copilot import agent, config


def _text(content):
    """Return message content as plain text (some providers return a list of content blocks)."""
    if isinstance(content, str):
        return content
    return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)


def _make_tool(spec):
    """Wrap one OpenAI-format tool spec from agent.TOOLS as a LangChain tool with the same schema."""
    fn = spec["function"]
    name = fn["name"]

    def run(**kwargs):
        output, _ = agent.run_tool(name, kwargs)
        return output

    return StructuredTool.from_function(
        func=run, name=name, description=fn["description"], args_schema=fn["parameters"]
    )


@lru_cache
def _agent():
    """Build the agent once per process."""
    model = ChatLiteLLM(
        model=config.LLM_MODEL,
        temperature=0,
        max_retries=3,
        # Same LiteLLM workaround as rag.py: the model map wrongly rejects temperature.
        model_kwargs={"allowed_openai_params": ["temperature"]},
    )
    return create_agent(
        model,
        tools=[_make_tool(spec) for spec in agent.TOOLS],
        system_prompt=agent.SYSTEM_PROMPT,
        middleware=[ModelCallLimitMiddleware(run_limit=agent.MAX_STEPS, exit_behavior="end")],
    )


def ask(question):
    """Answer a question with tools; return the answer, the tool trace and the number of LLM calls."""
    if not config.LLM_MODEL:
        raise RuntimeError("Set LLM_MODEL in .env")
    result = _agent().invoke({"messages": [HumanMessage(content=question)]})
    messages = result["messages"]
    # Model replies carry response metadata; a message injected by the limit middleware does not.
    replies = [m for m in messages if isinstance(m, AIMessage) and m.response_metadata]
    trace = [{"tool": call["name"], "args": call["args"]} for m in replies for call in m.tool_calls]
    last = messages[-1]
    if getattr(last, "tool_calls", None) or (isinstance(last, AIMessage) and not last.response_metadata):
        answer = "I could not finish within the step limit."
    else:
        answer = _text(last.content)
    return {"answer": answer, "trace": trace, "llm_calls": len(replies)}


if __name__ == "__main__":
    result = ask(" ".join(sys.argv[1:]))
    print(result["answer"])
    print("\nTools:", json.dumps(result["trace"]))
    print("LLM calls:", result["llm_calls"])