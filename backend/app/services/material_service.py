"""Material business logic: upload, text extraction, chunking, vectorization.

Follows the same pattern as CourseService: per-request instance, no direct
commit (transaction boundary handled by get_db dependency).
"""

import os
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple, List

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.config import settings
from app.models.material import Material
from app.models.material_chunk import MaterialChunk
from app.models.course import Course
from app.utils.file_parser import FileParser, SUPPORTED_EXTENSIONS, MIME_MAP
from app.utils.text_splitter import TextSplitter
from app.utils.embedding import get_embedding_client
from app.utils.exceptions import (
    AppException,
    NotFoundException,
    ForbiddenException,
)
from app.core.error_codes import ErrorCode


class MaterialService:
    """Handles material upload, listing, detail, vectorization, and deletion."""

    def __init__(self, db: AsyncSession):
        self.db = db

    # ── Upload ──

    async def upload(
        self, course_id: int, user_id: int, file: UploadFile
    ) -> dict:
        """Handle a file upload end-to-end: validate → save → parse → chunk.

        Does NOT vectorize — call vectorize() separately.
        """
        # 1. Validate file extension
        if not file.filename:
            raise AppException(ErrorCode.MATERIAL_002, "文件名不能为空")

        ext = Path(file.filename).suffix.lstrip(".").lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise AppException(
                ErrorCode.MATERIAL_002,
                f"不支持的文件格式: .{ext}（支持: {', '.join(sorted(SUPPORTED_EXTENSIONS))}）",
            )

        # 2. Validate course exists & ownership
        course = await self._get_course_or_404(course_id)
        if course.user_id != user_id:
            raise ForbiddenException(ErrorCode.COURSE_002, "只能操作自己的课程")

        # 3. Read file content & check size
        content = await file.read()
        max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
        if len(content) > max_bytes:
            raise AppException(
                ErrorCode.MATERIAL_003,
                f"文件大小超过限制（最大 {settings.MAX_UPLOAD_SIZE_MB} MB）",
            )

        # 4. Save file to disk
        upload_dir = Path(settings.UPLOAD_DIR) / str(course_id)
        upload_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        safe_name = f"{timestamp}_{file.filename}"
        file_path = upload_dir / safe_name
        file_path.write_bytes(content)

        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

        # 5. Extract text
        parsed_pages = FileParser.parse_pages(str(file_path), ext)
        raw_text = "\n\n".join(text for _, text in parsed_pages)

        # 6. Split into chunks
        chunk_items = []
        for page_number, page_text in parsed_pages:
            for chunk_text in TextSplitter.split_text(page_text, chunk_size=settings.RAG_CHUNK_SIZE, overlap=settings.RAG_CHUNK_OVERLAP):
                chunk_items.append((page_number, chunk_text))

        # 7. Create Material record
        title = Path(file.filename).stem
        material = Material(
            course_id=course_id,
            user_id=user_id,
            title=title,
            material_type="other",
            file_path=str(file_path),
            file_size=len(content),
            file_format=ext,
            raw_text=raw_text,
            chunk_count=len(chunk_items),
            is_vectorized=0,
            created_at=now,
            updated_at=now,
        )
        self.db.add(material)
        await self.db.flush()
        await self.db.refresh(material)

        # 8. Create MaterialChunk records
        for i, (page_number, chunk_text) in enumerate(chunk_items):
            chunk = MaterialChunk(
                material_id=material.id,
                course_id=course_id,
                chunk_index=i,
                chunk_text=chunk_text,
                token_count=len(chunk_text),  # approximate; tiktoken count done at split time
                page_number=page_number,
                created_at=now,
            )
            self.db.add(chunk)

        await self.db.flush()

        return {
            "id": material.id,
            "course_id": material.course_id,
            "title": material.title,
            "material_type": material.material_type,
            "file_format": material.file_format,
            "file_size": material.file_size,
            "chunk_count": material.chunk_count,
            "is_vectorized": material.is_vectorized,
            "created_at": material.created_at,
        }

    # ── Vectorize ──

    async def vectorize(self, material_id: int) -> dict:
        """Generate embeddings for all chunks and store in ChromaDB.

        Must be called after upload. The ChromaDB client is loaded from
        app.state via the module-level singleton.
        """
        material = await self._get_material_or_404(material_id)

        # Load chunks
        result = await self.db.execute(
            select(MaterialChunk)
            .where(MaterialChunk.material_id == material_id)
            .order_by(MaterialChunk.chunk_index)
        )
        chunks = result.scalars().all()

        if not chunks:
            raise AppException(ErrorCode.MATERIAL_001, "该资料没有文本分段，请重新上传")

        # Batch embed
        embedding_client = get_embedding_client()
        texts = [c.chunk_text for c in chunks]
        vectors = await embedding_client.embed_texts(texts)

        # Write to ChromaDB
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        chroma_path = Path(settings.CHROMA_PERSIST_DIR).resolve()
        chroma_path.mkdir(parents=True, exist_ok=True)

        client = chromadb.PersistentClient(
            path=str(chroma_path),
            settings=ChromaSettings(anonymized_telemetry=False),
        )

        collection_name = settings.CHROMA_COLLECTION_NAME
        # ChromaDB get_or_create is idempotent
        collection = client.get_or_create_collection(name=collection_name)

        # Build IDs, embeddings, metadata, documents
        ids = []
        embeddings = []
        metadatas = []
        documents = []

        for i, chunk in enumerate(chunks):
            vec_id = f"mat_{material_id}_chunk_{chunk.chunk_index}"
            ids.append(vec_id)
            embeddings.append(vectors[i])
            metadatas.append({
                "course_id": material.course_id,
                "material_id": material_id,
                "material_title": material.title,
                "chunk_index": chunk.chunk_index,
                "page_number": chunk.page_number or 0,
            })
            documents.append(chunk.chunk_text)
            # Also update the ORM record's vector_id
            chunk.vector_id = vec_id

        # Upsert to ChromaDB
        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            metadatas=metadatas,
            documents=documents,
        )

        # Mark as vectorized
        material.is_vectorized = 1
        material.updated_at = datetime.now(timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        await self.db.flush()

        return {
            "material_id": material.id,
            "chunk_count": material.chunk_count,
            "is_vectorized": material.is_vectorized,
        }

    # ── List / Detail / Delete ──

    async def list_materials(
        self,
        course_id: int,
        user_id: int,
        page: int,
        page_size: int,
    ) -> Tuple[List[dict], int]:
        """Paginated material list for a course."""
        course = await self._get_course_or_404(course_id)
        if course.user_id != user_id:
            raise ForbiddenException(ErrorCode.COURSE_002, "只能操作自己的课程")

        conditions = [Material.course_id == course_id]

        count_q = select(func.count(Material.id)).where(*conditions)
        total = (await self.db.execute(count_q)).scalar() or 0

        result = await self.db.execute(
            select(Material)
            .where(*conditions)
            .order_by(Material.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        materials = result.scalars().all()

        items = [
            {
                "id": m.id,
                "course_id": m.course_id,
                "title": m.title,
                "material_type": m.material_type,
                "file_format": m.file_format,
                "file_size": m.file_size,
                "chunk_count": m.chunk_count,
                "is_vectorized": m.is_vectorized,
                "created_at": m.created_at,
            }
            for m in materials
        ]
        return items, total

    async def get_detail(self, material_id: int) -> dict:
        """Material detail including all chunks."""
        material = await self._get_material_or_404(material_id)

        result = await self.db.execute(
            select(MaterialChunk)
            .where(MaterialChunk.material_id == material_id)
            .order_by(MaterialChunk.chunk_index)
        )
        chunks = result.scalars().all()

        preview_path = self._preview_path(material)
        page_numbers = [c.page_number for c in chunks if c.page_number]
        return {
            "id": material.id,
            "course_id": material.course_id,
            "title": material.title,
            "material_type": material.material_type,
            "file_format": material.file_format,
            "file_path": material.file_path,
            "file_size": material.file_size,
            "raw_text": material.raw_text,
            "chunk_count": material.chunk_count,
            "is_vectorized": material.is_vectorized,
            "chunks": [
                {
                    "id": c.id,
                    "chunk_index": c.chunk_index,
                    "chunk_text": c.chunk_text,
                    "token_count": c.token_count,
                    "vector_id": c.vector_id,
                    "page_number": c.page_number,
                }
                for c in chunks
            ],
            "created_at": material.created_at,
            "updated_at": material.updated_at,
            "preview_status": "ready" if preview_path.is_file() or material.file_format == "pdf" else "pending",
            "preview_url": f"/api/v1/materials/{material.id}/preview",
            "download_url": f"/api/v1/materials/{material.id}/download",
            "page_count": max(page_numbers, default=None),
        }

    @staticmethod
    def _preview_path(material: Material) -> Path:
        source = Path(material.file_path or "")
        return source.with_name(f"{source.stem}.preview.pdf")

    async def get_original_file(self, material_id: int, user_id: int) -> tuple[str, str, str]:
        material = await self._get_material_or_404(material_id)
        if material.user_id != user_id:
            raise ForbiddenException(ErrorCode.AUTH_003, "只能访问自己的资料")
        path = Path(material.file_path or "")
        if not path.is_file():
            raise NotFoundException(ErrorCode.MATERIAL_001, "原始文件不存在")
        return str(path), path.name, MIME_MAP.get(material.file_format or "", "application/octet-stream")

    async def get_preview_file(self, material_id: int, user_id: int) -> tuple[str, str]:
        material = await self._get_material_or_404(material_id)
        if material.user_id != user_id:
            raise ForbiddenException(ErrorCode.AUTH_003, "只能访问自己的资料")
        source = Path(material.file_path or "")
        if not source.is_file():
            raise NotFoundException(ErrorCode.MATERIAL_001, "原始文件不存在")
        if material.file_format == "pdf":
            return str(source), source.name
        preview = self._preview_path(material)
        if not preview.is_file() or preview.stat().st_mtime < source.stat().st_mtime:
            self._generate_preview(source, preview, material.file_format or "", material.raw_text or "")
        return str(preview), f"{material.title}.pdf"

    @staticmethod
    def _generate_preview(source: Path, preview: Path, file_format: str, raw_text: str) -> None:
        preview.parent.mkdir(parents=True, exist_ok=True)
        if file_format in {"docx", "pptx"}:
            executable = shutil.which("soffice") or shutil.which("libreoffice")
            if not executable:
                raise AppException(ErrorCode.MATERIAL_004, "服务器未安装 LibreOffice，无法生成 Office 预览")
            result = subprocess.run(
                [executable, "--headless", "--convert-to", "pdf", "--outdir", str(preview.parent), str(source)],
                capture_output=True, text=True, timeout=120, check=False,
            )
            converted = source.with_suffix(".pdf")
            if result.returncode != 0 or not converted.is_file():
                raise AppException(ErrorCode.MATERIAL_004, f"Office 预览转换失败: {result.stderr.strip()}")
            if converted != preview:
                converted.replace(preview)
            return
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
            from reportlab.pdfgen import canvas
        except ImportError as exc:
            raise AppException(ErrorCode.MATERIAL_004, "reportlab 未安装，无法生成文本预览") from exc
        font = "Helvetica"
        for candidate in ("C:/Windows/Fonts/msyh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
            if Path(candidate).is_file():
                pdfmetrics.registerFont(TTFont("PreviewFont", candidate)); font = "PreviewFont"; break
        doc = canvas.Canvas(str(preview), pagesize=A4)
        width, height = A4; y = height - 48; doc.setFont(font, 10)
        for paragraph in raw_text.splitlines() or [""]:
            line = ""
            for char in paragraph:
                if pdfmetrics.stringWidth(line + char, font, 10) > width - 96:
                    doc.drawString(48, y, line); y -= 16; line = char
                    if y < 48: doc.showPage(); doc.setFont(font, 10); y = height - 48
                else: line += char
            doc.drawString(48, y, line); y -= 16
            if y < 48: doc.showPage(); doc.setFont(font, 10); y = height - 48
        doc.save()

    async def delete(self, material_id: int) -> None:
        """Delete a material and its ChromaDB vectors.

        SQLAlchemy cascade handles the MaterialChunk rows.
        """
        material = await self._get_material_or_404(material_id)

        # Remove vectors from ChromaDB
        result = await self.db.execute(
            select(MaterialChunk.vector_id)
            .where(
                MaterialChunk.material_id == material_id,
                MaterialChunk.vector_id.isnot(None),
            )
        )
        vector_ids = [row[0] for row in result.all()]

        if vector_ids:
            try:
                import chromadb
                from chromadb.config import Settings as ChromaSettings

                chroma_path = Path(settings.CHROMA_PERSIST_DIR).resolve()
                client = chromadb.PersistentClient(
                    path=str(chroma_path),
                    settings=ChromaSettings(anonymized_telemetry=False),
                )
                collection = client.get_collection(
                    settings.CHROMA_COLLECTION_NAME
                )
                collection.delete(ids=vector_ids)
            except Exception:
                # If ChromaDB is unavailable, still delete the DB records
                pass

        # Delete file from disk
        if material.file_path and os.path.isfile(material.file_path):
            try:
                os.remove(material.file_path)
            except OSError:
                pass

        await self.db.delete(material)
        await self.db.flush()

    # ── Private helpers ──

    async def _get_material_or_404(self, material_id: int) -> Material:
        result = await self.db.execute(
            select(Material).where(Material.id == material_id)
        )
        material = result.scalar_one_or_none()
        if not material:
            raise NotFoundException(
                ErrorCode.MATERIAL_001, "资料不存在"
            )
        return material

    async def _get_course_or_404(self, course_id: int) -> Course:
        result = await self.db.execute(
            select(Course).where(Course.id == course_id)
        )
        course = result.scalar_one_or_none()
        if not course:
            raise NotFoundException(ErrorCode.COURSE_001, "课程不存在")
        return course
