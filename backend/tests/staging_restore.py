"""Restore one synthetic original into an empty LanceDB directory using the reindex path."""
import asyncio
import hashlib
import os
import tempfile
from uuid import uuid4


async def main():
    url = os.getenv("STAGING_CONVEX_URL")
    if not url or url != os.environ.get("CONVEX_URL"):
        raise SystemExit("A dedicated private staging deployment is required")
    with tempfile.TemporaryDirectory() as directory:
        os.environ["LANCEDB_PATH"] = directory
        from app.api.routes import _upload_to_convex_storage, resume_document
        from app.services.convex_service import get_convex_service
        from app.services.vector_store import get_vector_store
        from app.services.embedding_service import get_embedding_service
        import httpx

        db, store = get_convex_service(), get_vector_store()
        await store.initialize()
        doc, job = str(uuid4()), str(uuid4())
        text = "The cabinet is violet. Synthetic restore fixture " + doc
        original = text.encode("utf-16")
        checksum = hashlib.sha256(original).hexdigest()
        storage_id = await _upload_to_convex_storage(original, "text/plain")
        await db.create_document(doc, "cabinet.txt", "txt", storage_id=storage_id,
                                 sha256=checksum, file_size_bytes=len(original), job_id=job)
        record = {"docId": doc, "sourceType": "txt", "name": "cabinet.txt", "storageId": storage_id}
        try:
            async with httpx.AsyncClient(timeout=45) as client:
                source = await client.get(await db.get_document_download_url(doc))
                source.raise_for_status()
                assert hashlib.sha256(source.content).hexdigest() == checksum
            for attempt in range(2):
                if attempt:
                    job = str(uuid4())
                    assert await db.create_job(job, "txt", doc_id=doc)
                await resume_document(record, job)
                assert (await db.get_job(job))["status"] == "done"
                assert await store.published_counts(doc, job) == (1, 0)
            vector = await get_embedding_service().async_encode_query("What color is the cabinet?")
            evidence = await store.hybrid_search("cabinet", vector)
            assert len(evidence) == 1 and evidence[0]["content"] == text
            print("PASS source hash, UTF-16 restore into empty index, two reindexes and retrieved evidence")
        finally:
            if await db.begin_deletion(doc):
                await store.delete_by_doc_id(doc)
                await db.delete_document(doc)


if __name__ == "__main__":
    asyncio.run(main())
