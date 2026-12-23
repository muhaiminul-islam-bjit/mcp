# Learning Log and Reflection — DocumentMCP

**Project:** MCP Chat CLI with a custom MCP server (T1–T4)
**Repository:** https://github.com/muhaiminul-islam-bjit/mcp

---

## Step log

| # | Step | What I did | Outcome |
|---|---|---|---|
| 1 | Read the starter | Walked the scaffold: `main.py` wires a `Claude` service and MCP clients into `CliApp`; `core/chat.py` runs the tool-use loop; `core/cli_chat.py` resolves `@mentions` and `/commands`. Six `TODO`s in `mcp_server.py`, five in `mcp_client.py`. | Understood that the client already *expects* `docs://documents` and `docs://documents/{doc_id}` — the URI scheme was fixed by `cli_chat.py` before I wrote a line. |
| 2 | Set up the environment | `uv` was not on the machine, so I fell back to `python -m venv .venv` + `pip install`. | Learned why `USE_UV` exists in `.env`: `main.py` uses it to decide whether to spawn the server with `uv run mcp_server.py` or `python mcp_server.py`. Set it to `0`. |
| 3 | **T1 — tools** | Added `read_doc_contents` and `edit_document` with `@mcp.tool`, using `pydantic.Field` on each argument. | Field descriptions become the JSON Schema Claude actually reads. Without them the model has only the parameter name to go on. |
| 4 | T1 hardening | `edit_document` originally just called `.replace()`. If `old_str` was not present it silently did nothing and still reported success. Added an explicit check that raises. | A tool that lies about succeeding is worse than one that fails — the model has no way to notice and will build on a false premise. |
| 5 | **T2 — resources** | Added `docs://documents` (`application/json`) and the templated `docs://documents/{doc_id}` (`text/plain`). | The `{doc_id}` placeholder must match the function's parameter name exactly, otherwise FastMCP never binds it. The mime type is not decoration — the client branches on it. |
| 6 | **T3 — prompts** | Added `/format` and `/summarize` returning `base.UserMessage`. | `/format` instructs Claude to call `edit_document`, so running it genuinely mutates the store. This was the moment the three primitives clicked together: a *prompt* drives the model to use a *tool*. |
| 7 | **T4 — client** | Implemented `list_tools`, `call_tool`, `list_prompts`, `get_prompt`, `read_resource`, each unwrapping the MCP envelope (`result.tools`, `result.messages`, `result.contents[0]`). | `read_resource` is the only one with real logic: it decodes `application/json` with `json.loads` and returns everything else as text. |
| 8 | Wrote `smoke_test.py` | An end-to-end check that drives every tool, resource and prompt through the real `MCPClient` over stdio. | Runs with no API key and no network, so the server can be verified independently of the model — which also made the next step cheap. |
| 9 | Hit the `mcp` 2.x wall | A plain `pip install "mcp[cli]>=1.8.0"` pulled **mcp 2.4.1**, where `FastMCP` was renamed to `MCPServer`. The server died on its import line and the client only saw `ConnectionClosedError: Connection closed`. | Pinned `mcp[cli]>=1.8.0,<2` in `pyproject.toml` (matching the 1.x that `uv.lock` resolves) and noted it in the README. A stdio server's startup crash reaches the client as a closed pipe, never as the real traceback. |
| 10 | Verified the startup path | Ran `CliApp.initialize()` against the live server with a stubbed Claude, so no API call was made. | 6 resource ids reached `@` completion, 2 prompts reached `/` completion, and both tools reached the schema sent to Claude — `edit_document` with `doc_id`, `old_str`, `new_str`. Confirms the resource and prompt layers work before the model is involved. |
| 11 | Fixed the tool-dispatch error path | Reproduced an `UnboundLocalError` escaping `ToolManager.execute_tool_requests` when a tool call raises, fixed the status branch, and added a regression test that fails against the old code. | A bug found by reading beats one found during a demo. Verified the test catches it by reverting the fix and watching it drop to 10/11. |
| 12 | Documented and committed | Wrote the README run steps, the architecture one-pager, and this log. Committed T1–T4 as separate commits. Confirmed `.env` is gitignored and added `.env.example` in its place. | No secret ever entered the history. |

---

## What worked

Separating the three primitives by **who controls them** turned out to be the whole design,
and once I had that sentence the rest of the decisions made themselves. Tools are
model-controlled, so anything Claude might need to reach for mid-reasoning — read a
document, edit one — had to be a tool. Resources are application-controlled, so the id
list the CLI needs *at startup to build autocomplete*, before Claude is even in the
conversation, had to be a resource; so did the body of a document the user named
explicitly with `@plan.md`, because the intent is already unambiguous and inlining the
text saves an entire model round-trip. Prompts are user-controlled, so the multi-step
workflows a person invokes deliberately became `/format` and `/summarize`. The payoff
showed up in the architecture: the server is the only thing that touches the document
store, and `ToolManager.get_all_tools` merges tools across every connected client, so
pointing the CLI at a second server (`python main.py other_server.py`) extends what Claude
can do without one line changing in the chat loop. That is the actual promise of MCP, and
it is visible in roughly 150 lines of server code.

## What failed

The failures were all at the seams, not in the ideas. `uv` was not installed, which cost
the first half hour until I traced `USE_UV` in `.env` through to how `main.py` spawns the
server subprocess — a reminder that an MCP server is a *process*, and launching it is part
of the contract. The sharpest failure came from that same fact: `pip` happily installed
**mcp 2.4.1**, which renamed `FastMCP` to `MCPServer`, so the server crashed on its import
line and the client reported only `ConnectionClosedError: Connection closed`. The real
traceback was never in the client's output, because a stdio server's stderr dies with the
subprocess. I had to run `python mcp_server.py` by hand to see it, then pin
`mcp[cli]>=1.8.0,<2` to match what `uv.lock` resolves. My first `edit_document` used a bare `str.replace()`, so a mismatched
`old_str` was a silent no-op reported as success; I only caught it because the smoke test
asserted on the content afterwards rather than on the return value, and I would not have
caught it from a chat transcript at all. On the client side, I initially returned
`read_resource` results raw and got a Pydantic object where `cli_chat.py` expected a plain
`list[str]`, because I had skipped the mime-type branch. The deeper lesson is that stdio
gives you almost no debugging surface — `print()` in the server corrupts the JSON-RPC
stream — so I stopped trying to debug through the chat UI and wrote `smoke_test.py`
instead. The last failure I found was not mine: the provided
`core/tools.py` derives its error status from `tool_output` inside its own `except`
block, where that name is unbound whenever `call_tool` is what raised. I reproduced it
with a client whose transport dies mid-call — an `UnboundLocalError` escaped the handler
and killed the chat loop, while the real cause ("Connection closed") never reached the
model at all. The branch also labelled error payloads `success` when `tool_output` did
happen to be bound. An exception there means the call failed, full stop, so the status is
now a literal `error` and the real message is forwarded to Claude as a `tool_result`,
which lets the model retry or explain instead of the CLI dying.

## BJIT adoption idea

The pattern I would bring back to BJIT is a single internal **"Delivery Context" MCP
server** that every team points their Claude client at, instead of each engineer
re-pasting the same context into every chat. Mapped onto the three primitives: *resources*
would expose read-only, always-current context — the coding standards for a given stack,
a project's architecture decision records, the active sprint's issue list — which is
exactly the `docs://documents` case, cheap to read and available before the model is
involved. *Tools* would cover the actions an engineer wants Claude to take mid-task:
fetch a Jira or Redmine ticket by id, search Confluence, pull a PR diff, look up a
customer-specific convention. *Prompts* would encode the workflows we repeat across every
project and currently keep in people's heads — `/review-pr` with our actual review
checklist, `/write-test-plan` in our QA format, `/jp-client-summary` for the weekly report
our Japanese clients expect in a fixed shape. The value is that the workflow ships *with*
the capability: a new joiner running `/review-pr` gets the same checklist a ten-year
engineer does, and when the standard changes we update the server once rather than
chasing a dozen copies of a prompt. I would pilot it on one project with read-only
resources plus the ticket-lookup tool, which is low-risk and needs no write access
anywhere, measure whether it actually shortens ramp-up for a new team member, and only
then add write-capable tools behind review.
