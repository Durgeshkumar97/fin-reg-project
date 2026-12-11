| agent | run | correct | compliant_ok | tools_ok | avg LLM calls | median latency (s) | max latency (s) | code lines | extra packages |
|---|---|---|---|---|---|---|---|---|---|
| agent | 20261210-1414 | 20/20 | 13/13 | 20/20 | 1.85 | 1.92 | 3.32 | 96 | 0 |
| agent_langgraph | 20261210-1434 | 20/20 | 13/13 | 20/20 | 1.90 | 1.83 | 3.31 | 77 | 19 |
| agent_langchain | 20261211-2157 | 20/20 | 13/13 | 20/20 | 1.90 | 7.76 | 17.76 | 63 | 20 |
| agent_llamaindex | 20261211-2207 | 18/20 | 13/13 | 20/20 | 1.90 | 8.96 | 20.31 | 68 | 31 |
| agent_crewai | 20261210-1441 | 20/20 | 13/13 | 20/20 | 2.00 | 1.75 | 4.43 | 72 | n/a (other env) |

- code lines: non-blank, non-comment lines of the agent module. `agent` also defines the shared
  prompt, tool schemas and tool runner that every other version imports.
- extra packages: installed packages the framework pulls in beyond LiteLLM's own dependencies.
- Latency depends on free-tier API load; compare medians, and only between runs on the same day.
