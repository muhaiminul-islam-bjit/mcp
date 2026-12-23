# DocumentMCP — Architecture One-Pager

**MCP Chat** is a CLI that chats with Claude. Every document capability it has comes from
a separate MCP server process, not from the CLI itself. The CLI knows how to talk to
Claude and how to speak MCP; it knows nothing about documents.

## Flow

```mermaid
flowchart LR
    U([User]) -->|"text · @mention · /command"| CLI

    subgraph APP["MCP Chat process"]
        direction TB
        CLI["core/cli.py<br/>prompt_toolkit UI<br/>Tab completion"]
        CHAT["core/cli_chat.py<br/>resolves @mentions → resources<br/>resolves /commands → prompts"]
        LOOP["core/chat.py + core/tools.py<br/>tool-use loop"]
        MC["mcp_client.py — T4<br/>MCPClient session wrapper"]
        CLI --> CHAT --> LOOP --> MC
    end

    MC <-->|"MCP over stdio (JSON-RPC)"| SRV

    subgraph SRV["mcp_server.py — DocumentMCP subprocess"]
        direction TB
        T["T1 Tools<br/>read_doc_contents<br/>edit_document"]
        R["T2 Resources<br/>docs://documents<br/>docs://documents/{doc_id}"]
        P["T3 Prompts<br/>format · summarize"]
        D[("docs<br/>in-memory store")]
        T --> D
        R --> D
        P -.->|"instructs Claude<br/>to call T1"| T
    end

    LOOP <-->|"Messages API<br/>tools + tool_result"| API["Anthropic API<br/>Claude"]

    style APP fill:#eef4ff,stroke:#3b6ea5
    style SRV fill:#eefaf0,stroke:#3a8a5a
    style API fill:#fff6e6,stroke:#b5861f
```

**One turn, end to end.** The user types `/summarize report.pdf`. `cli_chat.py` sees the
`/` prefix, calls `get_prompt("summarize", {"doc_id": "report.pdf"})` over MCP, and seeds
the conversation with the messages the *server* wrote. `chat.py` sends those to Claude
along with the tool list gathered from every connected client. Claude answers with a
`tool_use` block for `read_doc_contents`; `tools.py` finds the client that owns that tool,
calls it, and feeds the `tool_result` back. The loop repeats until Claude stops asking for
tools, and the final text is printed. A `@report.pdf` mention takes a shorter path: the CLI
reads the resource itself and inlines the text, so no tool round-trip is needed at all.

## What is exposed, and why it is that kind of primitive

MCP's three primitives differ in **who decides to invoke them**. That is the whole basis
for the split below.

| # | Primitive | Name / URI | Who controls it | Why this primitive |
|---|---|---|---|---|
| T1 | Tool | `read_doc_contents(doc_id)` | Model | Claude must be able to pull a document *mid-reasoning*, when it discovers it needs one. A resource cannot do this: the model has no way to request one. |
| T1 | Tool | `edit_document(doc_id, old_str, new_str)` | Model | It mutates state, which is exactly what tools are for. Exact-match replace keeps the edit auditable and makes a bad call fail loudly instead of silently rewriting the doc. |
| T2 | Resource | `docs://documents` (JSON) | Application | The CLI needs the id list on startup to build `@` and `/` autocomplete — before Claude is in the conversation. Spending a model turn on a plain list would be wasteful and slow. |
| T2 | Resource | `docs://documents/{doc_id}` (text) | Application | When the user explicitly writes `@plan.md`, the intent is unambiguous. Reading it directly inlines the text in the first request and saves a whole tool round-trip. |
| T3 | Prompt | `/format <doc_id>` | User | A multi-step workflow — read, rewrite in Markdown, write back via `edit_document`. Keeping the wording on the server means the workflow ships with the capability instead of being hardcoded in the client. |
| T3 | Prompt | `/summarize <doc_id>` | User | A reusable, tuned instruction. The output shape (one paragraph, then bullets, no invented detail) is set once on the server and every client gets the same quality. |

**Design consequences.** The server is the only component that touches the `docs` store, so
adding a document is a one-line change in `mcp_server.py` and nothing else moves. The
transport is stdio, so `main.py` launches the server as a subprocess and the two never share
memory. `ToolManager.get_all_tools` merges tools across *all* connected clients, so pointing
the CLI at a second server (`python main.py other_server.py`) extends Claude's abilities
with no change to the chat loop. And because `/format` tells Claude to call `edit_document`
rather than returning edited text, a format run genuinely mutates the store — a later
`@report.pdf` sees the Markdown version.
