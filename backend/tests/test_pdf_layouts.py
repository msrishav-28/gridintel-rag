import io
import os
import unittest
from unittest.mock import patch

import httpx
import pymupdf
from PIL import Image, ImageDraw

from app.core.config import get_settings
from app.services.page_ocr import sarvam_text
from app.services.pdf_pages import iter_pages


class LayoutTests(unittest.TestCase):
    def test_columns_read_down_then_across(self):
        with pymupdf.open() as doc:
            page = doc.new_page()
            for y, left, right in [(80, "North A", "South A"), (100, "North B", "South B")]:
                page.insert_text((50, y), left)
                page.insert_text((350, y), right)
            data = doc.tobytes()
        page, = iter_pages(data, False, False)
        self.assertEqual(page.text.splitlines(), ["North A", "North B", "South A", "South B"])

    def test_ruled_table_keeps_cell_associations(self):
        with pymupdf.open() as doc:
            page = doc.new_page()
            for x in (50, 150, 250):
                page.draw_line((x, 50), (x, 110))
            for y in (50, 80, 110):
                page.draw_line((50, y), (250, y))
            for x, y, text in [(60, 70, "Cabinet"), (160, 70, "Colour"),
                               (60, 100, "Training"), (160, 100, "Violet")]:
                page.insert_text((x, y), text)
            data = doc.tobytes()
        page, = iter_pages(data, False, False)
        self.assertIn("|Training|Violet|", page.text.replace(" ", ""))

    def scanned_document(self):
        image = Image.new("RGB", (640, 400), "white")
        ImageDraw.Draw(image).text((60, 150), "TRAINING CABINET", fill="black", font_size=34)
        buffer = io.BytesIO()
        image.save(buffer, "PNG")
        with pymupdf.open() as doc:
            page = doc.new_page()
            page.insert_image(pymupdf.Rect(35, 50, 550, 450), stream=buffer.getvalue())
            page.insert_text((50, 790), "1")
            data = doc.tobytes()
        return data

    @unittest.skipUnless(os.environ.get("TESSDATA_PREFIX"), "requires English Tesseract trained data")
    def test_scan_with_footer_recovers_body_text(self):
        with patch.object(get_settings(), "PADDLE_LAYOUT_URL", None):
            page, = iter_pages(self.scanned_document(), False, False)
        self.assertIn("TRAINING CABINET", page.text.upper())

    def test_scanned_body_with_native_footer_selects_only_authorized_ocr(self):
        data = self.scanned_document()
        with patch.object(get_settings(), "PADDLE_LAYOUT_URL", "http://localhost:8080/layout-parsing"):
            local, = iter_pages(data, False, False)
            indic, = iter_pages(data, False, True)
        self.assertFalse(local.indic)
        self.assertTrue(indic.indic)
        self.assertTrue(local.ocr_image.startswith(b"\x89PNG"))


class SarvamTests(unittest.IsolatedAsyncioTestCase):
    async def test_parse_status_and_ordered_page_results(self):
        requests = []
        def respond(request):
            requests.append(request)
            if request.url.path.endswith("/parse"):
                return httpx.Response(201, json={"job_id": "example"})
            if request.url.path.endswith("/status"):
                return httpx.Response(200, json={"status": "completed"})
            blocks = [{"reading_order": 2, "text": "दूसरा"}, {"reading_order": 1, "text": "पहला"}]
            return httpx.Response(200, json={"documents": [{"pages": [{"blocks": blocks}]}]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            text = await sarvam_text(client, b"synthetic", "test-only")
        self.assertEqual(text, "पहला\n\nदूसरा")
        self.assertEqual(len(requests), 3)
        self.assertIn("Idempotency-Key", requests[0].headers)

    async def test_partial_result_fails_the_document(self):
        def respond(request):
            data = {"job_id": "sample"} if request.method == "POST" else {"status": "partially_completed"}
            return httpx.Response(200, json=data)
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            with self.assertRaisesRegex(ValueError, "partially_completed"):
                await sarvam_text(client, b"synthetic", "test-only")
