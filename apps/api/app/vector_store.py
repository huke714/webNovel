"""ChromaDB wrapper for three collections: chapter_summaries, key_events, example_fragments."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import get_settings

logger = logging.getLogger(__name__)

COLLECTIONS = ("chapter_summaries", "key_events", "example_fragments")


class VectorStore:
    def __init__(self) -> None:
        settings = get_settings()
        self._client = chromadb.HttpClient(
            host=settings.chroma_host,
            port=settings.chroma_port,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collections: dict[str, Any] = {}

    def _collection(self, name: str):
        if name not in self._collections:
            self._collections[name] = self._client.get_or_create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collections[name]

    @staticmethod
    def _doc_id(prefix: str, raw_id: str) -> str:
        return f"{prefix}_{raw_id}"

    def upsert_chapter_summary(
        self,
        chapter_id: str,
        book_id: str,
        summary: str,
        volume_id: str | None = None,
        order_index: int | None = None,
    ) -> str:
        col = self._collection("chapter_summaries")
        doc_id = self._doc_id("ch", chapter_id)
        metadata = {"book_id": book_id, "chapter_id": chapter_id}
        if order_index is not None:
            metadata["order_index"] = int(order_index)
        if volume_id:
            metadata["volume_id"] = volume_id
        col.upsert(ids=[doc_id], documents=[summary], metadatas=[metadata])
        return doc_id

    def delete_chapter_summary(self, chapter_id: str) -> None:
        self.delete("chapter_summaries", self._doc_id("ch", chapter_id))

    def upsert_key_event(
        self,
        event_id: str,
        book_id: str,
        text: str,
        chapter_id: str | None = None,
    ) -> str:
        col = self._collection("key_events")
        doc_id = self._doc_id("ev", event_id)
        metadata: dict[str, str] = {"book_id": book_id}
        if chapter_id:
            metadata["chapter_id"] = chapter_id
        col.upsert(ids=[doc_id], documents=[text], metadatas=[metadata])
        return doc_id

    def upsert_example_fragment(
        self,
        fragment_id: str,
        content: str,
        scene_tags: list[str] | None = None,
        book_id: str | None = None,
    ) -> str:
        col = self._collection("example_fragments")
        doc_id = self._doc_id("ex", fragment_id)
        metadata: dict[str, Any] = {}
        if scene_tags:
            metadata["scene_tags"] = ",".join(scene_tags)
        if book_id:
            metadata["book_id"] = book_id
        col.upsert(ids=[doc_id], documents=[content], metadatas=[metadata])
        return doc_id

    def query(
        self,
        collection: str,
        query_text: str,
        *,
        book_id: str | None = None,
        top_k: int = 5,
    ) -> list[dict[str, Any]]:
        col = self._collection(collection)
        where = {"book_id": book_id} if book_id else None
        try:
            result = col.query(
                query_texts=[query_text],
                n_results=top_k,
                where=where,
            )
        except Exception as e:
            logger.warning("Chroma query failed: %s", e)
            return []
        out: list[dict[str, Any]] = []
        if not result["documents"] or not result["documents"][0]:
            return out
        for i, doc in enumerate(result["documents"][0]):
            meta = (result.get("metadatas") or [[]])[0]
            dist = (result.get("distances") or [[]])[0]
            out.append(
                {
                    "text": doc,
                    "metadata": meta[i] if meta else {},
                    "distance": dist[i] if dist else None,
                    "id": (result.get("ids") or [[]])[0][i] if result.get("ids") else None,
                }
            )
        return out

    async def query_async(
        self,
        collection: str,
        query_text: str,
        *,
        book_id: str | None = None,
        top_k: int = 5,
    ) -> list[dict[str, Any]]:
        return await asyncio.to_thread(
            self.query,
            collection,
            query_text,
            book_id=book_id,
            top_k=top_k,
        )

    async def upsert_chapter_summary_async(
        self,
        chapter_id: str,
        book_id: str,
        summary: str,
        volume_id: str | None = None,
        order_index: int | None = None,
    ) -> str:
        return await asyncio.to_thread(
            self.upsert_chapter_summary,
            chapter_id,
            book_id,
            summary,
            volume_id,
            order_index,
        )

    async def upsert_example_fragment_async(
        self,
        fragment_id: str,
        content: str,
        scene_tags: list[str] | None = None,
        book_id: str | None = None,
    ) -> str:
        return await asyncio.to_thread(
            self.upsert_example_fragment,
            fragment_id,
            content,
            scene_tags,
            book_id,
        )

    async def delete_async(self, collection: str, doc_id: str) -> None:
        await asyncio.to_thread(self.delete, collection, doc_id)

    def delete(self, collection: str, doc_id: str) -> None:
        try:
            self._collection(collection).delete(ids=[doc_id])
        except Exception as e:
            logger.warning("Chroma delete failed: %s", e)


_vector_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStore()
    return _vector_store


def prompt_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]
