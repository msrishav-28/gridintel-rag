"""Page-scoped adapters for private PaddleOCR and opt-in Sarvam Document AI."""

import asyncio
import base64
import hashlib
from urllib.parse import quote

import httpx

from app.core.config import get_settings


async def recognize_page(image: bytes, indic: bool) -> str:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=60, follow_redirects=False) as client:
        if indic:
            async with asyncio.timeout(300):
                text = await sarvam_text(client, image, settings.SARVAM_API_KEY)
        else:
            headers = {}
            if settings.MODAL_OCR_KEY or settings.MODAL_OCR_SECRET:
                url = httpx.URL(settings.PADDLE_LAYOUT_URL)
                if (url.scheme != "https" or not url.host.endswith(".modal.run")
                        or not settings.MODAL_OCR_KEY or not settings.MODAL_OCR_SECRET):
                    raise ValueError("Modal OCR requires a Modal HTTPS endpoint and both proxy credentials")
                headers = {"Modal-Key": settings.MODAL_OCR_KEY, "Modal-Secret": settings.MODAL_OCR_SECRET}
            result = await client.post(settings.PADDLE_LAYOUT_URL, headers=headers, timeout=150, json={
                "file": base64.b64encode(image).decode("ascii"), "fileType": 1,
                "visualize": False, "returnMarkdownImages": False,
            })
            result.raise_for_status()
            pages = result.json()["result"]["layoutParsingResults"]
            if len(pages) != 1:
                raise ValueError("PaddleOCR returned an unexpected page count")
            text = pages[0]["markdown"]["text"]
    if not isinstance(text, str) or not text.strip():
        raise ValueError("OCR returned no readable text for this page")
    return text


async def sarvam_text(client, image, key):
    if not key:
        raise ValueError("Sarvam OCR requires a configured server credential")
    url = "https://api.sarvam.ai/doc-ai/v1/job"
    headers = {"api-subscription-key": key}
    submission = await client.post(
        url + "/parse", headers={**headers, "Idempotency-Key": hashlib.sha256(image).hexdigest()},
        files={"file": ("page.png", image, "image/png")},
        data={"language": "indic", "output_format": "json"},
    )
    submission.raise_for_status()
    job = url + "/" + quote(submission.json()["job_id"], safe="")
    while True:
        response = await client.get(job + "/status", headers=headers)
        response.raise_for_status()
        state = response.json()["status"]
        if state == "completed":
            break
        if state not in {"pending", "running", "accepted"}:
            raise ValueError(f"Sarvam OCR job ended with status {state}")
        await asyncio.sleep(3)
    result = await client.get(job + "/results", headers=headers)
    result.raise_for_status()
    docs = result.json()["documents"]
    if len(docs) != 1 or len(docs[0]["pages"]) != 1:
        raise ValueError("Sarvam returned an unexpected page count")
    blocks = sorted(docs[0]["pages"][0]["blocks"], key=lambda block: block["reading_order"])
    return "\n\n".join(block["text"] for block in blocks)
