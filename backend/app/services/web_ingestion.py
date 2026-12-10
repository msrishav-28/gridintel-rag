"""
web_ingestion.py - Ingest web pages into the RAG pipeline.

Tier 1: trafilatura
Tier 2: newspaper3k
Tier 3: BeautifulSoup4 + lxml
Tier 4: Playwright (gated by ENABLE_BROWSER_INGESTION)
"""

# CODEX-FIX: add tiered web ingestion with robots.txt checks and optional vision image chunks.

import asyncio
import logging
import uuid
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from app.services.public_web import fetch_public

from app.core.config import get_settings
from app.services.convex_service import get_convex_service
from app.services.document_processor import get_document_processor
from app.services.embedding_service import get_embedding_service
from app.services.vector_store import ChunkRecord, get_vector_store
from app.services.vision_service import get_vision_service

logger = logging.getLogger(__name__)
settings = get_settings()

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)


async def _is_robots_allowed(url: str) -> bool:
    parsed = urlparse(url)
    response = await fetch_public(f"{parsed.scheme}://{parsed.netloc}/robots.txt", 512_000)
    if response.status_code in {404, 410}:
        return True
    response.raise_for_status()
    rules = RobotFileParser()
    rules.parse(response.text.splitlines())
    return rules.can_fetch("GridIntel", url)


async def _browser_text(url: str) -> str:
    from playwright.async_api import async_playwright

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            context = await browser.new_context(service_workers="block", accept_downloads=False)
            await context.route_web_socket("**/*", lambda ws: ws.close())
            async def serve(route):
                try:
                    if route.request.method != "GET":
                        await route.abort()
                        return
                    response = await fetch_public(route.request.url)
                    await route.fulfill(status=response.status_code, body=response.content,
                                        content_type=response.headers["content-type"])
                except Exception:
                    await route.abort()
            await context.route("**/*", serve)
            page = await context.new_page()
            await page.goto(url, timeout=30000, wait_until="networkidle")
            return await page.locator("body").inner_text()
        finally:
            await browser.close()


async def _extract_page_images(html, base_url, max_images=8):
    from bs4 import BeautifulSoup

    images = []
    for index, img in enumerate(BeautifulSoup(html, "lxml").select("img[src]")[:max_images]):
        try:
            response = await fetch_public(urljoin(base_url, img["src"]))
            if response.is_success and response.headers["content-type"].startswith("image/"):
                images.append({"bytes": response.content, "page_number": 1, "image_index": index})
        except (ValueError, OSError, httpx.HTTPError, TimeoutError) as exc:
            logger.warning("Skipping inaccessible page image (%s)", type(exc).__name__)
    return images


async def ingest_url(url: str, doc_id: str, job_id: str) -> dict[str, int | str | None]:
    """
    Full URL ingestion pipeline.
    Updates Convex job status throughout.
    Returns { chunk_count, image_count, page_title, error }.
    """
    convex = get_convex_service()
    processor = get_document_processor()
    vision = get_vision_service()
    embedder = get_embedding_service()
    store = get_vector_store()

    try:
        await convex.update_job(
            job_id,
            status="processing",
            progress_message="Checking robots.txt...",
        )

        if not await _is_robots_allowed(url):
            raise ValueError(f"robots.txt disallows crawling {url}")

        await convex.update_job(job_id, progress_message="Fetching page content...")
        await convex.update_document(doc_id, ingestion_status="processing")

        from bs4 import BeautifulSoup
        import trafilatura

        prefs = await convex.get_settings() or {}
        response = await fetch_public(url)
        response.raise_for_status()
        base_url = str(response.url)
        soup = BeautifulSoup(response.text, "lxml")
        page_title = soup.title.get_text(strip=True) if soup.title else urlparse(base_url).netloc
        text = trafilatura.extract(response.text, include_tables=True, output_format="markdown")
        if not text:
            for tag in soup.select("script,style,nav,footer,header"):
                tag.decompose()
            text = soup.get_text(separator="\n", strip=True)
        if len(text.strip()) < 100 and prefs.get("enableBrowserIngestion", settings.ENABLE_BROWSER_INGESTION):
            text = await _browser_text(base_url)

        if not text:
            raise ValueError("All fetch strategies failed to extract meaningful content.")

        await convex.update_job(job_id, progress_message="Chunking and embedding text...")
        text_chunks = await processor._chunk_and_embed(
            text,
            doc_id,
            page_title or url,
            source_type="webpage",
            source_url=base_url,
        )

        image_chunks: list[ChunkRecord] = []
        if prefs.get("enableVision", settings.ENABLE_VISION):
            await convex.update_job(job_id, progress_message="Processing page images...")
            raw_images = await _extract_page_images(response.text, base_url)
            for image in raw_images:
                desc = await vision.describe_image(
                    image["bytes"],
                    image["page_number"],
                    image["image_index"],
                )
                if desc:
                    vector = (await embedder.async_encode_dense([desc]))[0]
                    image_chunks.append(
                        ChunkRecord(
                            chunk_id=str(uuid.uuid4()),
                            doc_id=doc_id,
                            doc_name=page_title or url,
                            source_type="webpage",
                            source_url=base_url,
                            page_number=1,
                            chunk_index=image["image_index"],
                            section_heading=None,
                            chunk_type="image_description",
                            content=desc,
                            vector=vector,
                        )
                    )

        all_chunks = text_chunks + image_chunks
        await convex.update_job(job_id, progress_message="Indexing into vector store...")
        if not all_chunks:
            raise ValueError('No readable web content')
        for chunk in all_chunks:
            chunk.chunk_id = job_id + ':' + chunk.chunk_id
        await store.add_chunks(all_chunks)

        try:
            await convex.finish_index(doc_id, job_id, len(all_chunks), len(image_chunks))
        except Exception:
            logger.exception("Index published; metadata reconciliation pending for job %s", job_id)
        return {
            "chunk_count": len(all_chunks),
            "image_count": len(image_chunks),
            "page_title": page_title,
            "error": None,
        }

    except Exception as exc:
        logger.error("URL ingestion failed for %s: %s", url, exc, exc_info=True)
        await convex.update_document(
            doc_id,
            ingestion_status="failed",
            error_message=str(exc) or type(exc).__name__,
        )
        await convex.update_job(job_id, status="failed", error_message=str(exc) or type(exc).__name__)
        return {"chunk_count": 0, "image_count": 0, "page_title": "", "error": str(exc)}
