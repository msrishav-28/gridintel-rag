"""Exercise the production image's native dependencies without provider accounts."""
import asyncio
import subprocess
import tempfile
from pathlib import Path

import torch
from docx import Document
from playwright.async_api import async_playwright
from torchvision.ops import nms

from app.services.legacy_word import parse_legacy_word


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
        text, _images = parse_legacy_word(doc)
        assert "Synthetic training cabinet" in text, text
        assert "Cabinet | Violet" in text, text
    print("PASS native torchvision, headless Chromium and legacy Word paragraph/table round trip")


if __name__ == "__main__":
    asyncio.run(main())
