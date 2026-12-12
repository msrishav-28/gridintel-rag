"""Exercise the production image's native dependencies without provider accounts."""
import asyncio
from pathlib import Path

import torch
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
    data = (Path(__file__).parent / "fixtures" / "cabinet-single.doc").read_bytes()
    assert data.startswith(bytes.fromhex("d0cf11e0"))
    text, _images = parse_legacy_word(data)
    assert "Synthetic training cabinet" in text, text
    assert "Cabinet | Violet" in text, text
    print("PASS native torchvision, headless Chromium and native Word 97 paragraph/table extraction")


if __name__ == "__main__":
    asyncio.run(main())
