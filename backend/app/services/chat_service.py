"""RAG-powered chat service with persisted conversation history."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.error_codes import ErrorCode
from app.models.conversation import Conversation
from app.models.conversation_message import ConversationMessage
from app.models.course import Course
from app.models.material import Material
from app.models.material_chunk import MaterialChunk
from app.utils.embedding import get_embedding_client
from app.utils.exceptions import ForbiddenException, NotFoundException
from app.utils.llm_client import get_llm_client


RAG_SYSTEM_PROMPT = """你是课程《{course_name}》的学习助手。请仅根据下方课程资料回答用户问题。

回答规则：
1. 只使用参考资料回答，不要引入课程资料之外的知识。
2. 如果资料不足，请说明“课程资料中暂未覆盖此内容”。
3. 每个使用资料支撑的段落末尾必须标注对应来源编号，例如：[来源1]；不要标注未使用的来源。
4. 使用中文，条理清晰、简洁准确。

课程信息：
- 课程名称：{course_name}
- 授课教师：{teacher}
- 学期：{semester}

参考资料：
{references}
"""


class ChatService:
    """Handles RAG chat, conversation listing, message history, and deletion."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def send_message(
        self,
        course_id: int,
        user_id: int,
        question: str,
        conversation_id: Optional[int] = None,
    ) -> dict:
        """Retrieve course context, call the LLM, and persist both messages."""
        course = await self._get_course_or_404(course_id)
        if course.user_id != user_id:
            raise ForbiddenException(ErrorCode.COURSE_002, "只能操作自己的课程")

        conversation = await self._get_or_create_conversation(
            course_id, user_id, question, conversation_id
        )
        retrieved = await self._retrieve_chunks(course_id, question)
        messages = await self._build_messages(course, question, retrieved, conversation.id)

        result = await get_llm_client().chat(messages)
        citations = self._build_citations(retrieved, result["content"])
        now = self._now()

        user_msg = ConversationMessage(
            conversation_id=conversation.id,
            role="user",
            content=question,
            created_at=now,
        )
        self.db.add(user_msg)

        assistant_msg = ConversationMessage(
            conversation_id=conversation.id,
            role="assistant",
            content=result["content"],
            citations=json.dumps(citations, ensure_ascii=False) if citations else None,
            token_count=result.get("token_count", 0),
            created_at=now,
        )
        self.db.add(assistant_msg)
        conversation.updated_at = now

        await self.db.flush()
        await self.db.refresh(assistant_msg)

        return {
            "answer": result["content"],
            "citations": citations,
            "conversation_id": conversation.id,
            "message_id": assistant_msg.id,
        }

    async def list_conversations(
        self, course_id: int, user_id: int, page: int, page_size: int
    ) -> Tuple[List[dict], int]:
        """List conversation headers for one course."""
        course = await self._get_course_or_404(course_id)
        if course.user_id != user_id:
            raise ForbiddenException(ErrorCode.COURSE_002, "只能操作自己的课程")

        conditions = [Conversation.course_id == course_id, Conversation.user_id == user_id]
        total = (
            await self.db.execute(select(func.count(Conversation.id)).where(*conditions))
        ).scalar() or 0
        result = await self.db.execute(
            select(Conversation)
            .where(*conditions)
            .order_by(Conversation.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        items = []
        for conversation in result.scalars().all():
            message_count = await self._count_where(
                ConversationMessage,
                ConversationMessage.conversation_id == conversation.id,
            )
            items.append({
                "id": conversation.id,
                "title": conversation.title,
                "message_count": message_count,
                "created_at": conversation.created_at,
                "updated_at": conversation.updated_at,
            })
        return items, total

    async def get_messages(
        self, conversation_id: int, user_id: int, course_id: Optional[int] = None
    ) -> List[dict]:
        """Return all messages in a conversation after user and course checks."""
        conversation = await self._get_conversation_or_404(conversation_id)
        if conversation.user_id != user_id:
            raise ForbiddenException(ErrorCode.AUTH_003, "只能查看自己的对话")
        if course_id is not None and conversation.course_id != course_id:
            raise NotFoundException(ErrorCode.CHAT_001, "对话不属于此课程")

        result = await self.db.execute(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation_id)
            .order_by(ConversationMessage.created_at)
        )

        items = []
        for message in result.scalars().all():
            citations = None
            if message.citations:
                try:
                    citations = json.loads(message.citations)
                    if isinstance(citations, list):
                        previous_pages = [item.get("page_number") for item in citations]
                        citations = await self._hydrate_page_numbers(citations)
                        if previous_pages != [item.get("page_number") for item in citations]:
                            message.citations = json.dumps(citations, ensure_ascii=False)
                except (json.JSONDecodeError, TypeError):
                    citations = None
            items.append({
                "id": message.id,
                "role": message.role,
                "content": message.content,
                "citations": citations,
                "token_count": message.token_count,
                "created_at": message.created_at,
            })
        return items

    async def delete_conversation(
        self, conversation_id: int, user_id: int, course_id: Optional[int] = None
    ) -> None:
        """Delete a conversation and cascade its messages."""
        conversation = await self._get_conversation_or_404(conversation_id)
        if conversation.user_id != user_id:
            raise ForbiddenException(ErrorCode.AUTH_003, "只能删除自己的对话")
        if course_id is not None and conversation.course_id != course_id:
            raise NotFoundException(ErrorCode.CHAT_001, "对话不属于此课程")
        await self.db.delete(conversation)
        await self.db.flush()

    async def _retrieve_chunks(self, course_id: int, question: str) -> List[dict]:
        """Query vector store when available, otherwise search uploaded text chunks."""
        vectorized_count = await self._count_where(
            Material,
            Material.course_id == course_id,
            Material.is_vectorized == 1,
        )
        if vectorized_count > 0:
            try:
                chunks = await self._retrieve_vector_chunks(course_id, question)
                if chunks:
                    return await self._hydrate_page_numbers(chunks)
            except Exception:
                # Learners should still be able to ask after upload even if
                # embedding/vector storage is unavailable. Fall through to SQLite.
                pass
        chunks = await self._retrieve_sqlite_chunks(course_id, question)
        return await self._hydrate_page_numbers(chunks)

    async def _hydrate_page_numbers(self, chunks: List[dict]) -> List[dict]:
        """Fill page numbers missing from legacy chunks and vector metadata.

        Older uploads were split from one large text string, so their chunks
        have no page_number. Locate those chunks in the source PDF once and
        persist the result. The database then also corrects stale Chroma
        metadata without requiring users to upload the material again.
        """
        if not chunks:
            return chunks

        material_ids = {int(chunk["material_id"]) for chunk in chunks}
        result = await self.db.execute(
            select(MaterialChunk, Material)
            .join(Material, Material.id == MaterialChunk.material_id)
            .where(MaterialChunk.material_id.in_(material_ids))
            .order_by(MaterialChunk.material_id, MaterialChunk.chunk_index)
        )
        rows = result.all()
        stored = {
            (material_chunk.material_id, material_chunk.chunk_index): material_chunk
            for material_chunk, _ in rows
        }

        # Prefer the authoritative database value over potentially stale
        # vector-store metadata.
        for chunk in chunks:
            saved = stored.get((int(chunk["material_id"]), int(chunk["chunk_index"])))
            if saved and saved.page_number:
                chunk["page_number"] = saved.page_number

        missing_material_ids = {
            int(chunk["material_id"])
            for chunk in chunks
            if not chunk.get("page_number")
        }
        if not missing_material_ids:
            return chunks

        from app.utils.file_parser import FileParser

        materials = {material.id: material for _, material in rows}
        for material_id in missing_material_ids:
            material = materials.get(material_id)
            if not material or not material.file_path or material.file_format != "pdf":
                continue
            try:
                pages = FileParser.parse_pages(material.file_path, material.file_format)
            except Exception:
                continue

            normalized_pages = [
                (page_number, self._normalize_for_page_match(text))
                for page_number, text in pages
            ]
            for saved, _ in rows:
                if saved.material_id != material_id or saved.page_number:
                    continue
                needle = self._normalize_for_page_match(saved.chunk_text or "")[:120]
                if len(needle) < 12:
                    continue
                for page_number, page_text in normalized_pages:
                    if needle in page_text:
                        saved.page_number = page_number
                        break

        await self.db.flush()
        for chunk in chunks:
            saved = stored.get((int(chunk["material_id"]), int(chunk["chunk_index"])))
            if saved and saved.page_number:
                chunk["page_number"] = saved.page_number
        return chunks

    @staticmethod
    def _normalize_for_page_match(text: str) -> str:
        return re.sub(r"\s+", "", text or "").lower()

    async def _retrieve_vector_chunks(self, course_id: int, question: str) -> List[dict]:
        query_vec = await get_embedding_client().embed_query(question)

        import chromadb
        from chromadb.config import Settings as ChromaSettings

        client = chromadb.PersistentClient(
            path=str(Path(settings.CHROMA_PERSIST_DIR).resolve()),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        collection = client.get_collection(settings.CHROMA_COLLECTION_NAME)
        fetch_k = settings.RAG_TOP_K * 3
        results = collection.query(
            query_embeddings=[query_vec],
            n_results=min(fetch_k, 50),
            where={"course_id": course_id},
            include=["documents", "metadatas", "distances"],
        )

        if not results["ids"] or not results["ids"][0]:
            return []

        chunks = []
        material_counts: Dict[int, int] = {}
        ids = results["ids"][0]
        docs = results["documents"][0] if results["documents"] else [""] * len(ids)
        metas = results["metadatas"][0] if results["metadatas"] else [{}] * len(ids)

        for index, chunk_id in enumerate(ids):
            meta = metas[index]
            material_id = meta.get("material_id", 0)
            if material_counts.get(material_id, 0) >= 2:
                continue
            material_counts[material_id] = material_counts.get(material_id, 0) + 1
            chunks.append({
                "chunk_id": chunk_id,
                "text": docs[index],
                "material_id": material_id,
                "material_title": meta.get("material_title", ""),
                "chunk_index": meta.get("chunk_index", 0),
                "page_number": meta.get("page_number", 0) or None,
            })
            if len(chunks) >= settings.RAG_TOP_K:
                break
        return chunks

    async def _retrieve_sqlite_chunks(self, course_id: int, question: str) -> List[dict]:
        """Fallback retrieval over parsed text chunks for not-yet-vectorized materials."""
        result = await self.db.execute(
            select(MaterialChunk, Material)
            .join(Material, Material.id == MaterialChunk.material_id)
            .where(MaterialChunk.course_id == course_id)
            .order_by(Material.updated_at.desc(), MaterialChunk.chunk_index)
            .limit(120)
        )
        rows = result.all()
        if not rows:
            return []

        terms = [term.lower() for term in self._question_terms(question)]
        scored = []
        for chunk, material in rows:
            text = chunk.chunk_text or ""
            lowered = text.lower()
            score = sum(lowered.count(term) for term in terms) if terms else 0
            scored.append((score, chunk, material))

        scored.sort(key=lambda item: (-item[0], item[1].chunk_index))
        selected = scored[: settings.RAG_TOP_K]
        return [
            {
                "chunk_id": f"sqlite_{chunk.id}",
                "text": chunk.chunk_text,
                "material_id": material.id,
                "material_title": material.title,
                "chunk_index": chunk.chunk_index,
                "page_number": chunk.page_number,
            }
            for _, chunk, material in selected
        ]

    async def _build_messages(
        self,
        course: Course,
        question: str,
        retrieved_chunks: List[dict],
        conversation_id: int,
    ) -> List[dict]:
        if retrieved_chunks:
            references = "\n\n".join(
                self._format_reference(index, chunk)
                for index, chunk in enumerate(retrieved_chunks, 1)
            )
        else:
            references = "（暂无可用课程资料。请先上传能解析出文字的资料。）"

        system_content = RAG_SYSTEM_PROMPT.format(
            course_name=course.name,
            teacher=course.teacher or "未知",
            semester=course.semester or "未知",
            references=references,
        )
        messages = [{"role": "system", "content": system_content}]
        history = await self._get_recent_history(
            conversation_id, settings.CHAT_MAX_HISTORY_TURNS
        )
        messages.extend({"role": item["role"], "content": item["content"]} for item in history)
        messages.append({"role": "user", "content": question})
        return messages

    async def _get_recent_history(self, conversation_id: int, max_turns: int) -> List[dict]:
        result = await self.db.execute(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation_id)
            .order_by(ConversationMessage.created_at.desc())
            .limit(max_turns * 2)
        )
        return [
            {"role": message.role, "content": message.content}
            for message in reversed(result.scalars().all())
        ]

    def _build_citations(self, chunks: List[dict], answer: str) -> List[dict]:
        used = {int(value) for value in re.findall(r"\[来源(\d+)\]", answer or "")}
        return [
            {
                "material_id": chunk["material_id"],
                "title": chunk["material_title"],
                "chunk_index": chunk["chunk_index"],
                "text": chunk["text"][:300],
                "page_number": chunk.get("page_number"),
                # Preserve the number used by the model's inline [来源N]
                # marker. Filtering unused chunks changes list positions.
                "source_number": index,
                "citation_id": f"m{chunk['material_id']}-c{chunk['chunk_index']}",
                "preview_url": f"/api/v1/materials/{chunk['material_id']}/preview",
            }
            for index, chunk in enumerate(chunks, 1)
            if index in used
        ]

    async def _get_or_create_conversation(
        self,
        course_id: int,
        user_id: int,
        question: str,
        conversation_id: Optional[int],
    ) -> Conversation:
        now = self._now()
        if conversation_id:
            conversation = await self._get_conversation_or_404(conversation_id)
            if conversation.user_id != user_id:
                raise ForbiddenException(ErrorCode.AUTH_003, "只能继续自己的对话")
            if conversation.course_id != course_id:
                raise NotFoundException(ErrorCode.CHAT_001, "对话不属于此课程")
            return conversation

        title = question[:40] + ("..." if len(question) > 40 else "")
        conversation = Conversation(
            user_id=user_id,
            course_id=course_id,
            title=title,
            created_at=now,
            updated_at=now,
        )
        self.db.add(conversation)
        await self.db.flush()
        await self.db.refresh(conversation)
        return conversation

    async def _get_course_or_404(self, course_id: int) -> Course:
        result = await self.db.execute(select(Course).where(Course.id == course_id))
        course = result.scalar_one_or_none()
        if not course:
            raise NotFoundException(ErrorCode.COURSE_001, "课程不存在")
        return course

    async def _get_conversation_or_404(self, conversation_id: int) -> Conversation:
        result = await self.db.execute(
            select(Conversation).where(Conversation.id == conversation_id)
        )
        conversation = result.scalar_one_or_none()
        if not conversation:
            raise NotFoundException(ErrorCode.CHAT_001, "对话不存在")
        return conversation

    async def _count_where(self, model, *conditions) -> int:
        result = await self.db.execute(select(func.count(model.id)).where(*conditions))
        return result.scalar() or 0

    @staticmethod
    def _format_reference(index: int, chunk: dict) -> str:
        page = f" 第 {chunk['page_number']} 页" if chunk.get("page_number") else ""
        return f"[来源{index}] 来自《{chunk['material_title']}》{page}\n{chunk['text']}"

    @staticmethod
    def _question_terms(question: str) -> List[str]:
        cleaned = "".join(char.lower() if char.isalnum() else " " for char in question)
        terms = [term for term in cleaned.split() if len(term) >= 2]
        return terms[:12]

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
