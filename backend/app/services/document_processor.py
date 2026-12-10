"""
document_processor.py - Parse, chunk, embed, and ingest documents into LanceDB.

Parsing tiers:
  PDF text    -> PyMuPDF layout extraction, page-scoped OCR and optional vision
  DOCX        -> python-docx (paragraphs + tables as markdown)
  Webpage     -> web_ingestion.py (separate module)
"""

# CODEX-FIX: replace simple LangChain loaders with tiered parsing, vision chunks, and LanceDB ingestion.

import asyncio
import hashlib
import io
import shutil
import subprocess
import tempfile
import logging
import uuid
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor

import pyarrow as pa
from app.services.pdf_pages import iter_pages
from app.services.page_ocr import recognize_page
from pathlib import Path

from app.core.config import get_settings
from app.services.convex_service import get_convex_service
from app.services.embedding_service import get_embedding_service
from app.services.vector_store import ChunkRecord, get_vector_store
from app.services.vision_service import get_vision_service

logger = logging.getLogger(__name__)


pdf_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pdf-parser")


@dataclass
class _MarkdownChunk:
    page_content: str
    metadata: dict[str, str]


class _MarkdownHeaderSplitter:
    """Small Markdown header splitter compatible with the local ingestion needs."""

    # CODEX-FIX: avoid langchain_text_splitters package-level optional imports at FastAPI startup.

    def __init__(self, headers_to_split_on: list[tuple[str, str]], strip_headers: bool = False):
        self._headers = sorted(headers_to_split_on, key=lambda item: len(item[0]), reverse=True)
        self._levels = {key: len(prefix) for prefix, key in headers_to_split_on}
        self._strip_headers = strip_headers

    def split_text(self, text: str) -> list[_MarkdownChunk]:
        chunks: list[_MarkdownChunk] = []
        current_lines: list[str] = []
        current_metadata: dict[str, str] = {}
        active_metadata: dict[str, str] = {}

        def flush() -> None:
            content = "\n".join(current_lines).strip()
            if content:
                chunks.append(_MarkdownChunk(content, current_metadata.copy()))
            current_lines.clear()

        for line in text.splitlines():
            matched = next(
                (
                    (prefix, key)
                    for prefix, key in self._headers
                    if line.startswith(f"{prefix} ")
                ),
                None,
            )
            if matched:
                flush()
                prefix, key = matched
                level = self._levels[key]
                active_metadata = {
                    item_key: item_value
                    for item_key, item_value in active_metadata.items()
                    if self._levels.get(item_key, 0) < level
                }
                active_metadata[key] = line[len(prefix) :].strip()
                current_metadata = active_metadata.copy()
                if not self._strip_headers:
                    current_lines.append(line)
                continue
            current_lines.append(line)

        flush()
        return chunks


class _RecursiveCharacterSplitter:
    """Character splitter with overlap and whitespace-aware boundaries."""

    # CODEX-FIX: keep chunking deterministic without importing optional NLP backends.

    def __init__(self, chunk_size: int, chunk_overlap: int):
        self._chunk_size = chunk_size
        self._chunk_overlap = min(chunk_overlap, max(chunk_size - 1, 0))

    def split_text(self, text: str) -> list[str]:
        cleaned = text.strip()
        if not cleaned:
            return []

        chunks: list[str] = []
        start = 0
        text_length = len(cleaned)
        while start < text_length:
            end = min(start + self._chunk_size, text_length)
            if end < text_length:
                boundary = max(
                    cleaned.rfind("\n\n", start, end),
                    cleaned.rfind("\n", start, end),
                    cleaned.rfind(". ", start, end),
                    cleaned.rfind(" ", start, end),
                )
                if boundary > start + self._chunk_size // 2:
                    end = boundary + 1
            chunk = cleaned[start:end].strip()
            if chunk:
                chunks.append(chunk)
            if end >= text_length:
                break
            start = max(end - self._chunk_overlap, start + 1)
        return chunks


class DocumentProcessor:
    HEADERS_TO_SPLIT = [("#", "h1"), ("##", "h2"), ("###", "h3")]
    CHUNK_SIZE = 1500
    CHUNK_OVERLAP = 200

    def __init__(self):
        self._settings = get_settings()
        self._splitter = _RecursiveCharacterSplitter(
            chunk_size=self.CHUNK_SIZE,
            chunk_overlap=self.CHUNK_OVERLAP,
        )
        self._header_splitter = _MarkdownHeaderSplitter(
            headers_to_split_on=self.HEADERS_TO_SPLIT,
            strip_headers=False,
        )

    async def ingest_file(
        self,
        file_bytes: bytes,
        filename: str,
        doc_id: str,
        job_id: str,
        storage_id: str | None = None,
        indic_ocr: bool = False,
    ) -> dict[str, int | str | None]:
        """
        Main entry point for file ingestion.
        Returns { chunk_count, image_count, error }.
        Updates Convex job and document status throughout.
        """
        convex = get_convex_service()
        ext = Path(filename).suffix.lower()
        source_type = self._source_type_from_extension(ext)

        try:
            await convex.update_job(
                job_id,
                status="processing",
                progress_message="Parsing document...",
            )
            await convex.update_document(
                doc_id,
                ingestion_status="processing",
                storage_id=storage_id,
            )

            if ext == ".pdf":
                chunk_count, image_count = await self._index_pdf(file_bytes, doc_id, filename, job_id, indic_ocr)
            else:
                if ext in (".docx", ".doc"):
                    if ext == ".doc":
                        file_bytes = await asyncio.to_thread(self._convert_legacy_word, file_bytes)
                    text_md, images = await self._parse_docx(file_bytes)
                elif ext == ".txt":
                    try:
                        text_md = file_bytes.decode("utf-16" if file_bytes.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
                    except UnicodeDecodeError as exc:
                        raise ValueError("Save the text file as UTF-8 or UTF-16 with a byte order mark.") from exc
                    if "\x00" in text_md:
                        raise ValueError("Expected a text file, received binary data.")
                    images = []
                else:
                    raise ValueError(f"Unsupported file type: {ext}")
                chunks = await self._chunk_and_embed(text_md, doc_id, filename, source_type)
                image_chunks = []
                if images and (await convex.get_settings() or {}).get("enableVision", self._settings.ENABLE_VISION):
                    image_chunks = await self._process_images(images, doc_id, filename, source_type)
                chunks.extend(image_chunks)
                if not chunks:
                    raise ValueError("No readable content was found in the document.")
                for chunk in chunks:
                    chunk.chunk_id = job_id + ':' + chunk.chunk_id
                await get_vector_store().add_chunks(chunks)
                chunk_count, image_count = len(chunks), len(image_chunks)

            try:
                await convex.finish_index(doc_id, job_id, chunk_count, image_count)
            except Exception:
                logger.exception("Index published; metadata reconciliation pending for job %s", job_id)
            logger.info(
                "Ingested %s: %s text chunks, %s image chunks",
                filename,
                chunk_count - image_count,
                image_count,
            )
            return {
                "chunk_count": chunk_count,
                "image_count": image_count,
                "error": None,
            }

        except Exception as exc:
            logger.error("Document ingestion failed for %s: %s", filename, exc, exc_info=True)
            await convex.update_document(
                doc_id,
                ingestion_status="failed",
                error_message=str(exc),
            )
            await convex.update_job(job_id, status="failed", error_message=str(exc))
            return {"chunk_count": 0, "image_count": 0, "error": str(exc)}

    def _source_type_from_extension(self, ext: str) -> str:
        if ext == ".pdf":
            return "pdf"
        if ext in (".docx", ".doc"):
            return "docx"
        if ext == ".txt":
            return "txt"
        return ext.lstrip(".")

    # -- PDF parsing ------------------------------------------------------------

    async def _index_pdf(self, data, doc_id, name, job_id, indic_ocr):
        store = get_vector_store()
        convex = get_convex_service()
        prefs = await convex.get_settings() or {}
        pages = iter_pages(data, prefs.get("enableVision", self._settings.ENABLE_VISION), indic_ocr)
        loop = asyncio.get_running_loop()
        count = images = remote_pages = 0
        schema = ChunkRecord.to_arrow_schema()
        try:
            with tempfile.TemporaryDirectory() as directory:
                path = str(Path(directory) / "chunks.arrow")
                with pa.OSFile(path, "wb") as output, pa.ipc.new_stream(output, schema) as writer:
                    while (page := await loop.run_in_executor(pdf_executor, next, pages, None)) is not None:
                        text = page.text
                        if page.ocr_image:
                            if page.indic:
                                remote_pages += 1
                                if remote_pages > self._settings.SARVAM_MAX_PAGES_PER_DOCUMENT:
                                    raise ValueError("Sarvam page budget reached; document was not indexed")
                            text = await recognize_page(page.ocr_image, page.indic)
                        chunks = await self._chunk_and_embed(text, doc_id, name, "pdf", page_number=page.number)
                        image_chunks = await self._process_images(page.images, doc_id, name, "pdf") if page.images else []
                        chunks.extend(image_chunks)
                        images += len(image_chunks)
                        for idx, chunk in enumerate(chunks, count):
                            chunk.chunk_id = job_id + ':' + chunk.chunk_id
                            chunk.chunk_index = idx
                        count += len(chunks)
                        if chunks:
                            writer.write_batch(pa.RecordBatch.from_pylist([c.model_dump() for c in chunks], schema=schema))
                        if page.number == 1 or page.number % 25 == 0 or page.number == page.total:
                            await convex.update_job(job_id, progress_message=f"Processed page {page.number} of {page.total}")
                if not count:
                    raise ValueError("No readable content was found in the document.")
                await store.publish_staged(doc_id, path)
        finally:
            await loop.run_in_executor(pdf_executor, pages.close)
        return count, images

    # -- DOCX parsing -----------------------------------------------------------

    @staticmethod
    def _convert_legacy_word(data: bytes) -> bytes:
        executable = shutil.which("soffice")
        if not executable:
            raise ValueError("Legacy Word conversion requires LibreOffice. Save the file as DOCX and retry.")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.doc"
            source.write_bytes(data)
            profile = (Path(directory) / "profile").as_uri()
            subprocess.run([executable, "-env:UserInstallation=" + profile, "--headless",
                            "--convert-to", "docx", "--outdir", directory, str(source)],
                           check=True, timeout=45, capture_output=True)
            return source.with_suffix(".docx").read_bytes()

    async def _parse_docx(self, docx_bytes: bytes) -> tuple[str, list[dict]]:
        return await asyncio.to_thread(self._parse_docx_sync, docx_bytes)

    def _parse_docx_sync(self, docx_bytes: bytes) -> tuple[str, list[dict]]:
        import docx

        doc = docx.Document(io.BytesIO(docx_bytes))
        parts: list[str] = []
        heading_map = {
            "Heading 1": "#",
            "Heading 2": "##",
            "Heading 3": "###",
            "Heading 4": "####",
        }

        for para in doc.paragraphs:
            style_name = para.style.name if para.style else ""
            prefix = heading_map.get(style_name, "")
            text = para.text.strip()
            if not text:
                continue
            parts.append(f"{prefix} {text}" if prefix else text)

        for table in doc.tables:
            rows_md: list[str] = []
            for row_index, row in enumerate(table.rows):
                cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                rows_md.append("| " + " | ".join(cells) + " |")
                if row_index == 0:
                    rows_md.append("| " + " | ".join(["---"] * len(cells)) + " |")
            parts.append("\n".join(rows_md))

        images: list[dict] = []
        image_index = 0
        for rel in doc.part.rels.values():
            if "image" in rel.reltype:
                try:
                    images.append(
                        {
                            "bytes": rel.target_part.blob,
                            "page_number": 1,
                            "image_index": image_index,
                            "context_text": "",
                        }
                    )
                    image_index += 1
                except Exception:
                    continue

        return "\n\n".join(parts), images

    # -- Chunking + embedding ---------------------------------------------------

    async def _chunk_and_embed(
        self,
        text_md: str,
        doc_id: str,
        doc_name: str,
        source_type: str,
        source_url: str | None = None,
        page_number: int | None = None,
    ) -> list[ChunkRecord]:
        if not text_md.strip():
            logger.warning("Empty text extracted for %s", doc_name)
            return []

        header_chunks = self._header_splitter.split_text(text_md)
        raw_chunks: list[dict[str, str | None]] = []
        for header_chunk in header_chunks:
            sub_chunks = self._splitter.split_text(header_chunk.page_content)
            for sub_chunk in sub_chunks:
                heading = " > ".join(
                    value for _, value in sorted(header_chunk.metadata.items()) if value
                ) or None
                raw_chunks.append({"text": sub_chunk, "heading": heading})

        if not raw_chunks:
            for sub_chunk in self._splitter.split_text(text_md):
                raw_chunks.append({"text": sub_chunk, "heading": None})

        texts = [str(chunk["text"]) for chunk in raw_chunks]
        vectors = await get_embedding_service().async_encode_dense(texts)

        records: list[ChunkRecord] = []
        for index, (chunk, vector) in enumerate(zip(raw_chunks, vectors, strict=True)):
            records.append(
                ChunkRecord(
                    chunk_id=str(uuid.uuid4()),
                    doc_id=doc_id,
                    doc_name=doc_name,
                    source_type=source_type,
                    source_url=source_url,
                    page_number=page_number,
                    chunk_index=index,
                    section_heading=chunk["heading"],
                    chunk_type="text",
                    content=str(chunk["text"]),
                    vector=vector,
                )
            )
        return records

    # -- Image processing -------------------------------------------------------

    async def _process_images(
        self,
        images: list[dict],
        doc_id: str,
        doc_name: str,
        source_type: str,
    ) -> list[ChunkRecord]:
        vision = get_vision_service()
        embedder = get_embedding_service()
        records: list[ChunkRecord] = []

        for image in images:
            description = await vision.describe_image(
                image_bytes=image["bytes"],
                page_number=image["page_number"],
                image_index=image["image_index"],
                context_text=image.get("context_text", ""),
            )
            if not description:
                continue
            vector = (await embedder.async_encode_dense([description]))[0]
            records.append(
                ChunkRecord(
                    chunk_id=str(uuid.uuid4()),
                    doc_id=doc_id,
                    doc_name=doc_name,
                    source_type=source_type,
                    source_url=None,
                    page_number=image["page_number"],
                    chunk_index=image["image_index"],
                    section_heading=None,
                    chunk_type="image_description",
                    content=description,
                    vector=vector,
                )
            )

        return records

    @staticmethod
    def compute_sha256(file_bytes: bytes) -> str:
        return hashlib.sha256(file_bytes).hexdigest()


_processor: DocumentProcessor | None = None


def get_document_processor() -> DocumentProcessor:
    global _processor
    if _processor is None:
        _processor = DocumentProcessor()
    return _processor
