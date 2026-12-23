# MCP Chat — DocumentMCP

A command-line chat application that talks to Claude through the Anthropic API and
gets all of its document capabilities from an **MCP (Model Context Protocol) server**
running as a separate process over stdio.

The server (`mcp_server.py`) owns a small in-memory set of documents and exposes them
three ways — as **tools** Claude can call, as **resources** the CLI reads directly, and
as **prompts** the user triggers with slash commands. The client (`mcp_client.py`) is a
thin wrapper around an MCP session that the rest of the app uses instead of speaking the
protocol itself.

## What was built

| | Task | Where | What |
|---|---|---|---|
| **T1** | Tools | `mcp_server.py` | `read_doc_contents`, `edit_document` |
| **T2** | Resources | `mcp_server.py` | `docs://documents`, `docs://documents/{doc_id}` |
| **T3** | Prompts | `mcp_server.py` | `/format`, `/summarize` |
| **T4** | Client | `mcp_client.py` | `list_tools`, `call_tool`, `list_prompts`, `get_prompt`, `read_resource` |

See [`docs/architecture.md`](docs/architecture.md) for the flow diagram and the reasoning
behind each choice, and [`docs/learning-log.md`](docs/learning-log.md) for the build log
and reflection.

## Prerequisites

- Python 3.10+
- An Anthropic API key

## Setup

### Step 1: Configure the environment variables

Copy the example file and fill in your own key:

```bash
cp .env.example .env
```

Then edit `.env`:

```
ANTHROPIC_API_KEY=""    # from https://platform.claude.com/keys/api-keys
CLAUDE_MODEL="claude-sonnet-5-5"
USE_UV=0                # 1 if you launch the server with uv, 0 for plain python
```

`.env` is listed in `.gitignore` and is never committed.

### Step 2: Install dependencies

#### Option 1: Setup with uv (recommended)

[uv](https://github.com/astral-sh/uv) is a fast Python package installer and resolver.

1. Install uv, if not already installed:

```bash
pip install uv
```

2. Create and activate a virtual environment:

```bash
uv venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

3. Install dependencies:

```bash
uv pip install -e .
```

4. Set `USE_UV=1` in `.env`, then run the project:

```bash
uv run main.py
```

#### Option 2: Setup without uv

1. Create and activate a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

2. Install dependencies:

```bash
pip install anthropic python-dotenv prompt-toolkit "mcp[cli]>=1.8.0,<2"
```

3. Set `USE_UV=0` in `.env`, then run the project:

```bash
python main.py
```

> **Version note:** `mcp` must be 1.x. In `mcp` 2.x `FastMCP` was renamed to `MCPServer`
> and this code will not import, so the dependency is pinned to `mcp[cli]>=1.8.0,<2`.

`main.py` starts `mcp_server.py` itself as a subprocess — you do not launch the server
separately.

## Verify the server without an API key

`smoke_test.py` drives every tool, resource and prompt through the real MCP client over
stdio. It needs no API key and makes no network calls:

```bash
python smoke_test.py
```

Expected output ends with `11/11 checks passed`.

## Usage

### Basic interaction

Type a message and press Enter to chat with the model.

```
> What is the condenser tower report about?
```

### Document retrieval (resources)

Use `@` followed by a document id to inline that document's contents into your query.
Press Tab to autocomplete — the ids come from the `docs://documents` resource.

```
> Tell me about @deposition.md
```

### Commands (prompts)

Use the `/` prefix to run a prompt defined by the MCP server. Commands autocomplete on Tab.

```
> /summarize deposition.md
> /format report.pdf
```

`/format` asks Claude to rewrite a document in Markdown using the `edit_document` tool, so
the change is written back into the server's document store and is visible to later reads.

### Inspecting the server with MCP Inspector

```bash
npx @modelcontextprotocol/inspector python mcp_server.py
```

## Development

### Adding new documents

Edit the `docs` dictionary in `mcp_server.py`.

### Project layout

```
.
├── main.py              # entry point: wires Claude + MCP clients into the CLI
├── mcp_server.py        # T1/T2/T3 — the DocumentMCP server
├── mcp_client.py        # T4 — MCP session wrapper
├── smoke_test.py        # end-to-end check, no API key needed
├── core/
│   ├── claude.py        # Anthropic API wrapper
│   ├── chat.py          # the tool-use loop
│   ├── cli_chat.py      # resolves @mentions and /commands before the loop
│   ├── cli.py           # prompt_toolkit UI, completion, key bindings
│   └── tools.py         # collects tools from all clients, dispatches calls
└── docs/
    ├── architecture.md  # flow diagram + tool/resource/prompt table
    └── learning-log.md  # step log and reflection
```

### Connecting additional MCP servers

Pass extra server scripts as arguments; each is started as its own client and its tools
join the pool Claude can call:

```bash
python main.py path/to/other_server.py
```

### Linting and typing check

There are no lint or type checks implemented.
