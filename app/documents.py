"""Document parsing."""
import logging
from pathlib import Path

from bs4 import BeautifulSoup
from pypdf import PdfReader

try:
    from docx import Document
except ImportError:
    Document = None

logger = logging.getLogger(__name__)


class UploadRejected(Exception):
    """Document rejected."""

    pass


class DocumentParser:
    """Parse various document types."""

    @staticmethod
    async def parse_pdf(path: Path) -> dict:
        """Parse a PDF file."""
        try:
            reader = PdfReader(str(path))
            text = ""
            for page in reader.pages:
                text += page.extract_text() or ""
            if not text.strip():
                raise UploadRejected("PDF has no text layer (scanned or image-only)")
            return {"text": text, "pages": len(reader.pages), "type": "pdf"}
        except Exception as e:
            raise UploadRejected(f"Cannot read PDF: {str(e)}")

    @staticmethod
    async def parse_docx(path: Path) -> dict:
        """Parse a Word document."""
        if Document is None:
            raise UploadRejected("Word documents require python-docx")
        try:
            doc = Document(str(path))
            text = "\n".join(p.text for p in doc.paragraphs)
            return {"text": text, "pages": len(doc.element.body), "type": "docx"}
        except Exception as e:
            raise UploadRejected(f"Cannot read Word document: {str(e)}")

    @staticmethod
    async def parse_text(path: Path) -> dict:
        """Parse plain text, markdown, CSV, or JSON."""
        try:
            text = path.read_text(encoding="utf-8")
            return {"text": text, "lines": len(text.splitlines()), "type": path.suffix.lstrip(".")}
        except Exception as e:
            raise UploadRejected(f"Cannot read text file: {str(e)}")

    @staticmethod
    async def parse(path: str) -> dict:
        """Parse a file and return its content."""
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"File not found: {path}")

        if p.stat().st_size > 15 * 1024 * 1024:
            raise UploadRejected("File exceeds 15 MB limit")

        suffix = p.suffix.lower()
        if suffix == ".pdf":
            return await DocumentParser.parse_pdf(p)
        elif suffix == ".docx":
            return await DocumentParser.parse_docx(p)
        elif suffix in [".txt", ".md", ".csv", ".json", ".log"]:
            return await DocumentParser.parse_text(p)
        else:
            raise UploadRejected(f"Unsupported file type: {suffix}")


class DocumentExplainer:
    """Extract structure and key information from documents."""

    @staticmethod
    def extract_key_numbers(text: str) -> list[str]:
        """Extract key numbers from text."""
        import re

        numbers = re.findall(r"\b(?:\d+%|\$?\d+(?:,\d{3})*(?:\.\d+)?|[A-Z]{3}\s+\d+)\b", text)
        return list(dict.fromkeys(numbers))[:5]

    @staticmethod
    def extract_summary(text: str, max_length: int = 150) -> str:
        """Extract a summary from the first paragraph(s)."""
        lines = [l.strip() for l in text.split("\n") if l.strip()]
        summary = ""
        for line in lines:
            if len(summary) + len(line) > max_length:
                break
            summary += line + " "
        return summary.strip()

    @staticmethod
    def extract_sections(text: str) -> list[str]:
        """Extract document sections."""
        import re

        sections = []
        for line in text.split("\n"):
            if re.match(r"^#+\s+", line) or re.match(r"^\d+\.\s+\S", line):
                sections.append(line.strip())
        return sections[:10]

    @staticmethod
    async def explain(doc: dict, level: str = "simple") -> dict:
        """Generate an explanation of a document."""
        text = doc.get("text", "")
        summary = DocumentExplainer.extract_summary(text)
        key_numbers = DocumentExplainer.extract_key_numbers(text)
        sections = DocumentExplainer.extract_sections(text)

        result = {
            "one_liner": f"A {doc.get('type', 'document')} with {len(text.splitlines())} lines.",
            "stats": {
                "type": doc.get("type"),
                "size": len(text),
                "lines": len(text.splitlines()),
            },
            "summary": summary,
            "key_numbers": key_numbers,
            "sections": sections,
        }

        if level == "detailed":
            result["key_points"] = text.split("\n")[:10]
            result["warnings"] = []
            result["actions"] = []

        return result
