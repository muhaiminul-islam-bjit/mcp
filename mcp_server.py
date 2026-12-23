from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.prompts import base
from pydantic import Field

mcp = FastMCP("DocumentMCP", log_level="ERROR")


docs = {
    "deposition.md": "This deposition covers the testimony of Angela Smith, P.E.",
    "report.pdf": "The report details the state of a 20m condenser tower.",
    "financials.docx": "These financials outline the project's budget and expenditures.",
    "outlook.pdf": "This document presents the projected future performance of the system.",
    "plan.md": "The plan outlines the steps for the project's implementation.",
    "spec.txt": "These specifications define the technical requirements for the equipment.",
}


# ---------------------------------------------------------------------------
# T1 - Tools
#
# Tools are model-controlled: Claude decides when to call them. Both tools are
# therefore given explicit names, descriptions and per-argument descriptions so
# the model can pick the right one without guessing.
# ---------------------------------------------------------------------------


@mcp.tool(
    name="read_doc_contents",
    description="Read the contents of a document and return it as a string.",
)
def read_document(
    doc_id: str = Field(description="Id of the document to read"),
) -> str:
    if doc_id not in docs:
        raise ValueError(f"Doc with id {doc_id} not found")

    return docs[doc_id]


@mcp.tool(
    name="edit_document",
    description=(
        "Edit a document by replacing a string in the document's content "
        "with a new string."
    ),
)
def edit_document(
    doc_id: str = Field(description="Id of the document that will be edited"),
    old_str: str = Field(
        description=(
            "The text to replace. Must match exactly, including whitespace."
        )
    ),
    new_str: str = Field(
        description="The new text to insert in place of the old text"
    ),
) -> str:
    if doc_id not in docs:
        raise ValueError(f"Doc with id {doc_id} not found")

    if old_str not in docs[doc_id]:
        raise ValueError(f"Text to replace was not found in doc {doc_id}")

    docs[doc_id] = docs[doc_id].replace(old_str, new_str)

    return docs[doc_id]


# ---------------------------------------------------------------------------
# T2 - Resources
#
# Resources are application-controlled: the CLI reads them directly to power
# "@" autocomplete and to inline document text into a query. They are plain
# reads with no side effects, which is why they are resources and not tools.
# ---------------------------------------------------------------------------


@mcp.resource("docs://documents", mime_type="application/json")
def list_docs() -> list[str]:
    """Return the ids of every document the server knows about."""
    return list(docs.keys())


@mcp.resource("docs://documents/{doc_id}", mime_type="text/plain")
def fetch_doc(doc_id: str) -> str:
    """Return the full contents of a single document."""
    if doc_id not in docs:
        raise ValueError(f"Doc with id {doc_id} not found")

    return docs[doc_id]


# ---------------------------------------------------------------------------
# T3 - Prompts
#
# Prompts are user-controlled: they surface in the CLI as "/format <doc_id>"
# and "/summarize <doc_id>". Each returns the messages that seed the
# conversation, so the workflow lives on the server instead of in the client.
# ---------------------------------------------------------------------------


@mcp.prompt(
    name="format",
    description="Rewrites the contents of the document in Markdown format.",
)
def format_document(
    doc_id: str = Field(description="Id of the document to format"),
) -> list[base.Message]:
    prompt = f"""
    Your goal is to reformat a document to be written with markdown syntax.

    The id of the document you need to reformat is:
    <document_id>
    {doc_id}
    </document_id>

    Add in headers, bullet points, tables, etc as necessary. Feel free to add in extra text, but don't change the meaning of the report.
    Use the 'edit_document' tool to edit the document. After the document has been edited, respond with the final version of the doc. Don't explain your changes.
    """

    return [base.UserMessage(prompt)]


@mcp.prompt(
    name="summarize",
    description="Summarizes the contents of the document.",
)
def summarize_document(
    doc_id: str = Field(description="Id of the document to summarize"),
) -> list[base.Message]:
    prompt = f"""
    Your goal is to produce a short summary of a document.

    The id of the document you need to summarize is:
    <document_id>
    {doc_id}
    </document_id>

    Use the 'read_doc_contents' tool to read the document before you summarize it.
    Write the summary as a single paragraph of at most three sentences, followed by
    a bulleted list of the key points. Keep the author's meaning intact and don't
    invent any detail that is not in the document. Respond with the summary only.
    """

    return [base.UserMessage(prompt)]


if __name__ == "__main__":
    mcp.run(transport="stdio")
