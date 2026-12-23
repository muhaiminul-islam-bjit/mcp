from mcp.server.fastmcp import FastMCP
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


# TODO: Write a prompt to rewrite a doc in markdown format
# TODO: Write a prompt to summarize a doc


if __name__ == "__main__":
    mcp.run(transport="stdio")
