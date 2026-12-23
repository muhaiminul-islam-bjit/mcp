"""End-to-end check of the DocumentMCP server over stdio.

Exercises every tool, resource and prompt through the real MCP client, so it
proves T1-T4 work without needing an Anthropic API key or any network access.

    python smoke_test.py
"""

import sys
import types
import asyncio

from mcp_client import MCPClient
from core.tools import ToolManager

PYTHON = sys.executable


def check(label: str, condition: bool, detail: str = "") -> bool:
    mark = "PASS" if condition else "FAIL"
    print(f"[{mark}] {label}" + (f" -> {detail}" if detail else ""))
    return condition


async def check_tool_failure_is_reported() -> bool:
    """A dead transport must reach Claude as a tool_result, not crash the loop.

    Regression test: the error branch of ToolManager.execute_tool_requests used
    to read tool_output, which is unbound when call_tool is what raised. The
    UnboundLocalError escaped and the real failure never reached the model.
    """

    class BoomClient:
        async def list_tools(self):
            return [types.SimpleNamespace(name="read_doc_contents")]

        async def call_tool(self, name, args):
            raise ConnectionError("Connection closed")

    message = types.SimpleNamespace(
        content=[
            types.SimpleNamespace(
                type="tool_use",
                id="toolu_regression",
                name="read_doc_contents",
                input={"doc_id": "plan.md"},
            )
        ]
    )

    try:
        blocks = await ToolManager.execute_tool_requests(
            {"doc": BoomClient()}, message
        )
    except Exception as exc:
        return check(
            "Tool failure is reported, not raised",
            False,
            f"{type(exc).__name__}: {exc}",
        )

    ok = (
        len(blocks) == 1
        and blocks[0]["is_error"] is True
        and "Connection closed" in blocks[0]["content"]
    )
    return check(
        "Tool failure is reported, not raised",
        ok,
        "is_error=True, real message forwarded to Claude" if ok else str(blocks),
    )


async def main() -> int:
    results: list[bool] = []

    async with MCPClient(command=PYTHON, args=["mcp_server.py"]) as client:
        # --- T1: tools ---------------------------------------------------
        tools = {tool.name for tool in await client.list_tools()}
        results.append(
            check(
                "T1 tools advertised",
                {"read_doc_contents", "edit_document"} <= tools,
                ", ".join(sorted(tools)),
            )
        )

        read = await client.call_tool(
            "read_doc_contents", {"doc_id": "deposition.md"}
        )
        read_text = read.content[0].text
        results.append(
            check(
                "T1 read_doc_contents returns the document",
                "Angela Smith" in read_text,
                read_text,
            )
        )

        await client.call_tool(
            "edit_document",
            {
                "doc_id": "deposition.md",
                "old_str": "Angela Smith",
                "new_str": "Angela Smith-Jones",
            },
        )
        after = await client.call_tool(
            "read_doc_contents", {"doc_id": "deposition.md"}
        )
        after_text = after.content[0].text
        results.append(
            check(
                "T1 edit_document persists the change",
                "Angela Smith-Jones" in after_text,
                after_text,
            )
        )

        missing = await client.call_tool(
            "read_doc_contents", {"doc_id": "nope.md"}
        )
        results.append(
            check("T1 unknown doc id is reported as an error", missing.isError)
        )

        # --- T2: resources -----------------------------------------------
        doc_ids = await client.read_resource("docs://documents")
        results.append(
            check(
                "T2 docs://documents lists ids as JSON",
                isinstance(doc_ids, list) and "plan.md" in doc_ids,
                str(doc_ids),
            )
        )

        plan = await client.read_resource("docs://documents/plan.md")
        results.append(
            check(
                "T2 docs://documents/{doc_id} returns text",
                isinstance(plan, str) and "plan outlines" in plan,
                plan,
            )
        )

        # --- T3: prompts ---------------------------------------------------
        prompts = {prompt.name for prompt in await client.list_prompts()}
        results.append(
            check(
                "T3 prompts advertised",
                {"format", "summarize"} <= prompts,
                ", ".join(sorted(prompts)),
            )
        )

        fmt = await client.get_prompt("format", {"doc_id": "report.pdf"})
        results.append(
            check(
                "T3 /format renders a user message naming the doc",
                len(fmt) == 1
                and fmt[0].role == "user"
                and "report.pdf" in fmt[0].content.text,
            )
        )

        summary = await client.get_prompt("summarize", {"doc_id": "spec.txt"})
        results.append(
            check(
                "T3 /summarize renders a user message naming the doc",
                len(summary) == 1
                and summary[0].role == "user"
                and "spec.txt" in summary[0].content.text,
            )
        )

    # T4 is the client itself: every call above went through MCPClient.
    results.append(check("T4 MCPClient served every call above", all(results)))

    # The tool-dispatch error path, which needs no server.
    results.append(await check_tool_failure_is_reported())

    passed = sum(1 for r in results if r)
    print(f"\n{passed}/{len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    sys.exit(asyncio.run(main()))
