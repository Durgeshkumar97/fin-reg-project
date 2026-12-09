| agent | run | correct | compliant_ok | tools_ok | avg LLM calls | median latency (s) | max latency (s) | code lines | extra packages |
|---|---|---|---|---|---|---|---|---|---|
| agent | 20261209-1539 | 18/20 | 13/13 | 20/20 | 1.90 | 1.98 | 4.08 | 96 | 0 |
| agent_langgraph | 20261209-1603 | 20/20 | 13/13 | 20/20 | 1.85 | 2.53 | 12.51 | 77 | 19 |
| agent_langchain | 20261209-1625 | 20/20 | 13/13 | 20/20 | 1.85 | 3.08 | 26.35 | 63 | 20 |

- code lines: non-blank, non-comment lines of the agent module. `agent` also defines the shared
  prompt, tool schemas and tool runner that every other version imports.
- extra packages: installed packages the framework pulls in beyond LiteLLM's own dependencies.
- Latency depends on free-tier API load; compare medians, and only between runs on the same day.
