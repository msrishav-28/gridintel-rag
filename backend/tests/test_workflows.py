import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch

import pymupdf

from app.core.exceptions import ServiceUnavailableError
from app.services.convex_service import ConvexService
from app.services.document_processor import DocumentProcessor
from app.services.vector_store import VectorStore


class WorkflowTests(unittest.IsolatedAsyncioTestCase):
    async def test_upload_burst_respects_capacity_until_background_processing_finishes(self):
        import asyncio
        import httpx
        from fastapi import FastAPI
        from app.api import routes

        app = FastAPI()
        app.include_router(routes.router)
        app.dependency_overrides[routes.enforce_api_key] = lambda: None
        app.dependency_overrides[routes.enforce_rate_limit] = lambda: None
        started, release = asyncio.Event(), asyncio.Event()
        async def process(*args):
            started.set()
            await release.wait()

        processor = Mock()
        processor.ingest_file = process
        database = AsyncMock()
        database.get_document_by_hash.return_value = None
        database.create_document.return_value = "synthetic"
        with patch.object(routes, "upload_slots", asyncio.Semaphore(1)), patch.object(
            routes, "get_document_processor", return_value=processor
        ), patch.object(routes, "get_convex_service", return_value=database), patch.object(
            routes, "_upload_to_convex_storage", new=AsyncMock(return_value="synthetic")
        ):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                async def upload():
                    return await client.post("/api/v1/documents/upload", files={"file": ("test.txt", b"synthetic")})
                first = asyncio.create_task(upload())
                try:
                    await asyncio.wait_for(started.wait(), 5)
                    burst = await asyncio.gather(*(upload() for _ in range(8)))
                    self.assertTrue(all(r.status_code == 503 and r.headers["Retry-After"] == "5" for r in burst))
                    self.assertEqual(database.create_document.await_count, 1)
                finally:
                    release.set()
                self.assertEqual((await first).status_code, 202)
                self.assertEqual((await upload()).status_code, 202)

    def test_remote_failover_only_sends_to_approved_providers(self):
        from app.services.llm_service import LLMService, query_preferences
        service = LLMService()
        token = query_preferences.set({"llmProvider": "groq"})
        try:
            with patch.object(service.settings, "REMOTE_FALLBACK_PROVIDERS", []):
                self.assertEqual(service._provider_order(), ["groq"])
            with patch.object(service.settings, "REMOTE_FALLBACK_PROVIDERS", ["gemini", "groq"]):
                self.assertEqual(service._provider_order(), ["groq", "gemini"])
        finally:
            query_preferences.reset(token)

    def test_generated_citations_use_only_sources_referenced_in_answer(self):
        from app.services.rag_engine import RAGEngine
        chunks = [{"doc_name": "A"}, {"doc_name": "B", "page_number": 7}]
        answer, sources = RAGEngine._resolve_evidence("Violet [S2]. Again [S2].", chunks)
        self.assertEqual(sources, [chunks[1]])
        self.assertIn("[Source: B, page 7]", answer)
        for invalid in ("Unsupported.", "Unknown [S0]", "Unknown [S3]", "Mixed [S1] [S9]"):
            with self.assertRaises(ServiceUnavailableError):
                RAGEngine._resolve_evidence(invalid, chunks)

    async def test_missing_database_cannot_acknowledge_a_write(self):
        service = ConvexService()
        service.enabled = False
        with self.assertRaises(ServiceUnavailableError):
            await service.create_session()

    async def test_database_error_is_distinct_from_empty_library(self):
        service = ConvexService()
        service.enabled = True
        service._client = Mock()
        service._client.query.side_effect = RuntimeError("offline")
        with self.assertRaises(ServiceUnavailableError):
            await service.list_documents()

    async def test_optional_message_fields_match_database_contract(self):
        service = ConvexService()
        service.enabled = True
        service._client = Mock()
        from app.core.security import current_user
        current_user.set("test-reader")
        await service.save_exchange("s", "question", "answer", [
            {"docId": "d", "docName": "manual", "pageNumber": None, "chunkIndex": 0}
        ], "local", 0)
        args = service._client.mutation.call_args.args[1]
        self.assertEqual(args["durationMs"], 0)
        self.assertNotIn("pageNumber", args["citations"][0])
        self.assertEqual(args["citations"][0]["chunkIndex"], 0)

    async def test_pdf_page_two_survives_index_and_reopen(self):
        from app.services.vector_store import settings

        with tempfile.TemporaryDirectory() as directory, patch.object(settings, "LANCEDB_PATH", directory):
            store = VectorStore()
            await store.initialize()
            with pymupdf.open() as pdf:
                pdf.new_page().insert_text((50, 50), "Synthetic manual overview")
                pdf.new_page().insert_text((50, 50), "The training cabinet is violet.")
                content = pdf.tobytes()
            vector = [1.0] + [0.0] * 1023
            embedder = Mock()
            embedder.async_encode_dense = AsyncMock(side_effect=lambda texts: [vector for _ in texts])
            metadata = AsyncMock()
            metadata.get_settings.return_value = {}
            metadata.finish_index.side_effect = ConnectionError("completion unavailable")
            with patch("app.services.document_processor.get_embedding_service", return_value=embedder), patch(
                "app.services.document_processor.get_convex_service", return_value=metadata
            ), patch("app.services.document_processor.get_vector_store", return_value=store):
                result = await DocumentProcessor().ingest_file(content, "manual.pdf", "manual", "job")
            self.assertIsNone(result["error"])
            reopened = VectorStore()
            await reopened.initialize()
            self.assertEqual(await reopened.published_counts("manual", "job"), (2, 0))
            self.assertIsNone(await reopened.published_counts("manual", "another-job"))
            self.assertFalse(any(call.kwargs.get("status") == "failed" for call in metadata.update_job.await_args_list))
            rows = await reopened.dense_search(vector)
            self.assertEqual([row["page_number"] for row in rows if "violet" in row["content"]], [2])

    async def test_failed_reindex_preserves_existing_rows(self):
        from app.services.vector_store import settings, ChunkRecord

        with tempfile.TemporaryDirectory() as directory, patch.object(settings, "LANCEDB_PATH", directory):
            store = VectorStore()
            await store.initialize()
            vector = [1.0] + [0.0] * 1023
            def record(doc_id, version):
                return ChunkRecord(chunk_id=doc_id+version, doc_id=doc_id, doc_name=doc_id,
                                   source_type="txt", source_url=None, page_number=None,
                                   chunk_index=0, section_heading=None, chunk_type="text",
                                   content=version, vector=vector)
            await store.add_chunks([record("one", "before")])
            await store.add_chunks([record("two", "before")])
            with self.assertRaises(ValueError):
                await store.add_chunks([record("one", "bad"), record("two", "bad")])
            await store.add_chunks([record("one", "after")])
            rows = await store.dense_search(vector)
            self.assertEqual({row["chunk_id"] for row in rows}, {"oneafter", "twobefore"})

    async def test_empty_upload_cannot_be_marked_indexed(self):
        from app.services.document_processor import DocumentProcessor
        metadata = AsyncMock()
        with patch("app.services.document_processor.get_convex_service", return_value=metadata):
            result = await DocumentProcessor().ingest_file(b"", "empty.txt", "doc", "job")
        self.assertTrue(result["error"])
        self.assertEqual(metadata.update_job.await_args.kwargs["status"], "failed")
