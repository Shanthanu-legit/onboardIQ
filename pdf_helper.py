from pathlib import Path
from pypdf import PdfReader

POLICIES_DIR = Path("policies")


def load_policy_pages(max_chars_per_doc: int = 8000) -> list[dict]:
    """Reads all PDFs in policies/ and returns page-level text entries."""
    if not POLICIES_DIR.exists():
        return []

    pages = []
    for pdf_path in sorted(POLICIES_DIR.glob("*.pdf")):
        try:
            reader = PdfReader(str(pdf_path))
            used_chars = 0
            for idx, page in enumerate(reader.pages, start=1):
                text = (page.extract_text() or "").strip()
                if not text:
                    continue
                remaining = max_chars_per_doc - used_chars
                if remaining <= 0:
                    break
                clipped = text[:remaining]
                used_chars += len(clipped)
                pages.append({
                    "file": pdf_path.name,
                    "page": idx,
                    "text": clipped,
                })
        except Exception as e:
            pages.append({
                "file": pdf_path.name,
                "page": 0,
                "text": f"[Error reading PDF: {e}]",
            })
    return pages


def build_policy_context() -> tuple[str, list[dict]]:
    """Builds a readable context string for Gemini plus source references."""
    pages = load_policy_pages()
    if not pages:
        return "No policy PDFs are currently loaded.", []

    blocks = []
    sources = []
    for item in pages:
        label = f"{item['file']} (Page {item['page']})"
        blocks.append(f"--- SOURCE: {label} ---\n{item['text']}")
        sources.append({"file": item["file"], "page": item["page"]})

    return "\n\n".join(blocks), sources