"""The same agent as agent.py, built as an explicit LangGraph state graph.

Graph: START -> model -> (tool calls? -> tools -> model) -> END
Reuses agent.py's prompt, tool schemas and tool functions, so only the orchestration differs.

Run: uv run python -m fin_reg_copilot.agent_langgraph "Is arbitrage permitted in a Balanced Hybrid Fund?"
"""
import json
import sys
from functools import lru_cache

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_litellm import ChatLiteLLM
from langgraph.graph import END, START, MessagesState, StateGraph

from fin_reg_copilot import agent, config


class State(MessagesState):
    """Conversation messages plus a count of model calls (used for the step limit and the eval)."""

    llm_calls: int


def _text(content):
    """Return message content as plain text (some providers return a list of content blocks)."""
    if isinstance(content, str):
        return content
    return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)


def run_tools(state):
    """Execute every tool call in the last model message with the shared tool functions."""
    last = state["messages"][-1]
    results = []
    for call in last.tool_calls:
        output, _ = agent.run_tool(call["name"], call["args"])
        results.append(ToolMessage(content=output, tool_call_id=call["id"]))
    return {"messages": results}


@lru_cache
def _graph():
    """Build and compile the graph once per process."""
    model = ChatLiteLLM(
        model=config.LLM_MODEL,
        temperature=0,
        max_retries=3,
        # Same LiteLLM workaround as rag.py: the model map wrongly rejects temperature.
        model_kwargs={"allowed_openai_params": ["temperature"]},
    ).bind_tools(agent.TOOLS)

    def call_model(state):
        response = model.invoke(state["messages"])
        return {"messages": [response], "llm_calls": state["llm_calls"] + 1}

    def route(state):
        last = state["messages"][-1]
        if getattr(last, "tool_calls", None) and state["llm_calls"] < agent.MAX_STEPS:
            return "tools"
        return END

    graph = StateGraph(State)
    graph.add_node("model", call_model)
    graph.add_node("tools", run_tools)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", route, ["tools", END])
    graph.add_edge("tools", "model")
    return graph.compile()


def ask(question):
    """Answer a question with tools; return the answer, the tool trace and the number of LLM calls."""
    if not config.LLM_MODEL:
        raise RuntimeError("Set LLM_MODEL in .env")
    state = _graph().invoke({
        "messages": [SystemMessage(content=agent.SYSTEM_PROMPT), HumanMessage(content=question)],
        "llm_calls": 0,
    })
    messages = state["messages"]
    trace = [
        {"tool": call["name"], "args": call["args"]}
        for m in messages if isinstance(m, AIMessage)
        for call in m.tool_calls
    ]
    last = messages[-1]
    if getattr(last, "tool_calls", None):
        answer = "I could not finish within the step limit."
    else:
        answer = _text(last.content)
    return {"answer": answer, "trace": trace, "llm_calls": state["llm_calls"]}


if __name__ == "__main__":
    result = ask(" ".join(sys.argv[1:]))
    print(result["answer"])
    print("\nTools:", json.dumps(result["trace"]))
    print("LLM calls:", result["llm_calls"])