"""Exercise the production image's native dependencies without provider accounts."""
import asyncio
import io
import subprocess
import tempfile
from pathlib import Path

import torch
from docx import Document
from playwright.async_api import async_playwright
from torchvision.ops import nms

from app.services.document_processor import DocumentProcessor


async def main():
    assert nms(torch.tensor([[0., 0., 2., 2.]]), torch.ones(1), 0.5).tolist() == [0]
    async with async_playwright() as driver:
        browser = await driver.chromium.launch()
        page = await browser.new_page()
        await page.set_content('<main></main><script>document.querySelector("main").textContent="Violet"</script>')
        assert await page.locator("main").inner_text() == "Violet"
        await browser.close()
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        word = Document()
        word.add_paragraph("Synthetic training cabinet")
        table = word.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "Cabinet"
        table.cell(0, 1).text = "Violet"
        word.save(directory / "original.docx")
        subprocess.run(["soffice", "-env:UserInstallation=" + (directory / "profile").as_uri(),
                        "--headless", "--convert-to", "doc:MS Word 97", "--outdir", temporary,
                        str(directory / "original.docx")], check=True, timeout=60)
        doc = (directory / "original.doc").read_bytes()
        assert doc.startswith(bytes.fromhex("d0cf11e0"))
        converted = DocumentProcessor._convert_legacy_word(doc)
        restored = Document(io.BytesIO(converted))
        assert restored.paragraphs[0].text == "Synthetic training cabinet"
        assert restored.tables[0].cell(0, 1).text == "Violet"
    print("PASS native torchvision, headless Chromium and legacy Word paragraph/table round trip")


if __name__ == "__main__":
    asyncio.run(main())
