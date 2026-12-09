"""The same agent as agent.py, built with LlamaIndex's FunctionAgent (an async workflow).

Reuses agent.py's prompt, tool schemas and tool functions; LlamaIndex supplies the agent loop.

Run: uv run python -m fin_reg_copilot.agent_llamaindex "Is arbitrage permitted in a Balanced Hybrid Fund?"
"""
import asyncio
import json
import sys
from dataclasses import dataclass, field

from llama_index.core.agent.workflow import AgentOutput, FunctionAgent, ToolCallResult
from llama_index.core.tools import FunctionTool, ToolMetadata
from llama_index.core.workflow.errors import WorkflowRuntimeError
from llama_index.llms.litellm import LiteLLM

from fin_reg_copilot import agent, config


@dataclass
class _SchemaMetadata(ToolMetadata):
    """Tool metadata that sends a fixed JSON schema (the one in agent.TOOLS) to the model."""

    parameters: dict = field(default_factory=dict)

    def get_parameters_dict(self) -> dict:
        return self.parameters


def _make_tool(spec):
    """Wrap one OpenAI-format tool spec from agent.TOOLS as a LlamaIndex tool with the same schema."""
    fn = spec["function"]
    name = fn["name"]

    def run(**kwargs):
        output, _ = agent.run_tool(name, kwargs)
        return output

    metadata = _SchemaMetadata(
        description=fn["description"], name=name, fn_schema=None, parameters=fn["parameters"]
    )
    return FunctionTool(fn=run, metadata=metadata)


async def _run(question):
    """Run the agent workflow once; return (answer, trace, number of LLM calls)."""
    llm = LiteLLM(
        model=config.LLM_MODEL,
        temperature=0,
        max_retries=3,
        # Same LiteLLM workaround as rag.py: the model map wrongly rejects temperature.
        additional_kwargs={"allowed_openai_params": ["temperature"]},
    )
    workflow = FunctionAgent(
        tools=[_make_tool(spec) for spec in agent.TOOLS],
        llm=llm,
        system_prompt=agent.SYSTEM_PROMPT,
        streaming=False,
    )
    # LlamaIndex stops when the iteration count reaches max_iterations, including on a final
    # answer, so +1 allows the same MAX_STEPS model calls as the other versions.
    handler = workflow.run(user_msg=question, max_iterations=agent.MAX_STEPS + 1)
    trace, llm_calls = [], 0
    async for event in handler.stream_events():
        if isinstance(event, AgentOutput):
            llm_calls += 1
        elif isinstance(event, ToolCallResult):
            trace.append({"tool": event.tool_name, "args": event.tool_kwargs})
    output = await handler
    return output.response.content or "", trace, llm_calls


def ask(question):
    """Answer a question with tools; return the answer, the tool trace and the number of LLM calls."""
    if not config.LLM_MODEL:
        raise RuntimeError("Set LLM_MODEL in .env")
    try:
        answer, trace, llm_calls = asyncio.run(_run(question))
    except WorkflowRuntimeError:
        return {"answer": "I could not finish within the step limit.", "trace": [],
                "llm_calls": agent.MAX_STEPS + 1}
    return {"answer": answer, "trace": trace, "llm_calls": llm_calls}


if __name__ == "__main__":
    result = ask(" ".join(sys.argv[1:]))
    print(result["answer"])
    print("\nTools:", json.dumps(result["trace"]))
    print("LLM calls:", result["llm_calls"])