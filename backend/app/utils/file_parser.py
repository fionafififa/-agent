"""File text extraction — parses PDF, DOCX, PPTX, TXT, MD files.

Supported formats (MVP):
    - PDF  (text-based; scanned/image PDF returns empty string)
    - DOCX (Word 2007+)
    - PPTX (PowerPoint 2007+)
    - TXT  (UTF-8 / GBK auto-detection)
    - MD   (treated as plain text)

Usage:
    from app.utils.file_parser import FileParser
    text = FileParser.parse("/path/to/file.pdf", "pdf")
"""

from pathlib import Path
from typing import Optional

from app.utils.exceptions import AppException
from app.core.error_codes import ErrorCode

# --- Per-format parsers ---


def _parse_pdf(file_path: str) -> str:
    """Extract text from a text-based PDF via pdfplumber.

    Returns an empty string for scanned/image-heavy PDFs (no OCR in MVP).
    """
    try:
        import pdfplumber
    except ImportError:
        raise AppException(
            ErrorCode.MATERIAL_004,
            "pdfplumber 未安装，无法解析 PDF 文件",
        )

    pages_text: list[str] = []
    try:
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    pages_text.append(page_text)
    except Exception as e:
        raise AppException(
            ErrorCode.MATERIAL_004,
            f"PDF 解析失败: {e}",
        )

    text = "\n\n".join(pages_text).strip()
    if not text:
        raise AppException(
            ErrorCode.MATERIAL_004,
            "未能从 PDF 中提取到文本（可能是扫描版或图片型 PDF，MVP 暂不支持 OCR）",
        )
    return text


def _parse_docx(file_path: str) -> str:
    """Extract text from a Word .docx file."""
    try:
        from docx import Document
    except ImportError:
        raise AppException(
            ErrorCode.MATERIAL_004,
            "python-docx 未安装，无法解析 Word 文件",
        )

    try:
        doc = Document(file_path)
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        text = "\n".join(paragraphs)
    except Exception as e:
        raise AppException(
            ErrorCode.MATERIAL_004,
            f"Word 文档解析失败: {e}",
        )

    if not text.strip():
        raise AppException(
            ErrorCode.MATERIAL_004,
            "Word 文档中未提取到文本内容",
        )
    return text


def _parse_pptx(file_path: str) -> str:
    """Extract text from a PowerPoint .pptx file."""
    try:
        from pptx import Presentation
    except ImportError:
        raise AppException(
            ErrorCode.MATERIAL_004,
            "python-pptx 未安装，无法解析 PowerPoint 文件",
        )

    try:
        prs = Presentation(file_path)
        slides_text: list[str] = []
        for i, slide in enumerate(prs.slides, 1):
            slide_parts: list[str] = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    for para in shape.text_frame.paragraphs:
                        t = para.text.strip()
                        if t:
                            slide_parts.append(t)
            if slide_parts:
                slides_text.append(f"[Slide {i}]\n" + "\n".join(slide_parts))
        text = "\n\n".join(slides_text)
    except Exception as e:
        raise AppException(
            ErrorCode.MATERIAL_004,
            f"PowerPoint 解析失败: {e}",
        )

    if not text.strip():
        raise AppException(
            ErrorCode.MATERIAL_004,
            "PowerPoint 文件中未提取到文本内容",
        )
    return text


def _parse_plain(file_path: str) -> str:
    """Read plain-text file with encoding auto-detection (UTF-8 → GBK → latin-1)."""
    raw = Path(file_path).read_bytes()

    for encoding in ("utf-8", "gbk", "latin-1"):
        try:
            return raw.decode(encoding).strip()
        except (UnicodeDecodeError, UnicodeError):
            continue

    # Last resort
    return raw.decode("utf-8", errors="replace").strip()


# --- Format → parser mapping ---

_PARSERS = {
    "pdf": _parse_pdf,
    "docx": _parse_docx,
    "pptx": _parse_pptx,
    "txt": _parse_plain,
    "md": _parse_plain,
    "markdown": _parse_plain,
}

# Whitelist of supported extensions for upload validation
SUPPORTED_EXTENSIONS = frozenset({"pdf", "docx", "pptx", "txt", "md"})

MIME_MAP = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "txt": "text/plain",
    "md": "text/markdown",
}


class FileParser:
    """Unified file-parsing facade."""

    @staticmethod
    def parse(file_path: str, file_format: str) -> str:
        """Extract all text from *file_path*.

        Args:
            file_path: Absolute or relative path to the file.
            file_format: Lower-case extension, e.g. ``"pdf"``.

        Returns:
            Extracted plain text (may be empty for unsupported types).

        Raises:
            AppException(MATERIAL_004): on parse failure or empty output.
        """
        fmt = file_format.lower().lstrip(".")
        parser = _PARSERS.get(fmt)
        if parser is None:
            raise AppException(
                ErrorCode.MATERIAL_002,
                f"不支持的文件格式: .{fmt}（支持的格式: {', '.join(sorted(SUPPORTED_EXTENSIONS))}）",
            )
        return parser(file_path)

    @staticmethod
    def parse_pages(file_path: str, file_format: str) -> list[tuple[int, str]]:
        """Extract logical pages so chunks never cross a source page boundary."""
        fmt = file_format.lower().lstrip(".")
        if fmt == "pdf":
            import pdfplumber
            with pdfplumber.open(file_path) as pdf:
                pages = [(index, (page.extract_text() or "").strip()) for index, page in enumerate(pdf.pages, 1)]
            return [(number, text) for number, text in pages if text]
        if fmt == "pptx":
            from pptx import Presentation
            pages = []
            for index, slide in enumerate(Presentation(file_path).slides, 1):
                text = "\n".join(shape.text.strip() for shape in slide.shapes if hasattr(shape, "text") and shape.text.strip())
                if text: pages.append((index, text))
            return pages
        text = FileParser.parse(file_path, fmt)
        if fmt in {"txt", "md"}:
            page_size = 2400
            return [(index + 1, text[offset:offset + page_size]) for index, offset in enumerate(range(0, len(text), page_size))]
        return [(1, text)]

    @staticmethod
    def is_supported(file_format: str) -> bool:
        """Return True if *file_format* can be parsed."""
        return file_format.lower().lstrip(".") in _PARSERS
