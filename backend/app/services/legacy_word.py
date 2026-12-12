"""Extract native Writer HTML table rows directly from binary Word documents."""
from pathlib import Path
import shutil
import subprocess
import tempfile

from bs4 import BeautifulSoup


def parse_legacy_word(data: bytes) -> tuple[str, list[dict]]:
    executable = shutil.which("soffice")
    if not executable:
        raise ValueError("Legacy Word conversion requires LibreOffice.")
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        source = directory / "source.doc"
        source.write_bytes(data)
        subprocess.run([
            executable, "-env:UserInstallation=" + (directory / "profile").as_uri(),
            "--headless", "--convert-to", "html:HTML (StarWriter)", "--outdir", temporary, str(source),
        ], check=True, timeout=60, capture_output=True)
        html = source.with_suffix(".html")
        if not html.exists():
            raise ValueError("LibreOffice could not open this Word document.")
        soup = BeautifulSoup(html.read_bytes(), "lxml")
        parts, images = [], []
        body = soup.body or soup
        for element in body.find_all(["p", "h1", "h2", "h3", "h4", "table", "img"]):
            if element.name == "img":
                path = (directory / element.get("src", "")).resolve()
                if path.parent == directory.resolve() and path.is_file() and path not in (source, html):
                    images.append({"bytes": path.read_bytes(), "page_number": 1,
                                   "image_index": len(images), "context_text": ""})
                continue
            if element.name != "table":
                if element.find_parent("table") is None:
                    text = element.get_text(" ", strip=True)
                    if text:
                        prefix = "#" * int(element.name[1]) + " " if element.name.startswith("h") else ""
                        parts.append(prefix + text)
                continue
            rows = []
            for row in element.find_all("tr"):
                if row.find_parent("table") is not element:
                    continue
                cells = [cell.get_text(" ", strip=True) for cell in row.find_all(["th", "td"], recursive=False)]
                if any(cells):
                    rows.append(cells)
            if rows:
                parts.append(" | ".join(rows[0]))
                for cells in rows[1:]:
                    fields = [f"{rows[0][i]}: {value}" if i < len(rows[0]) and rows[0][i]
                              else value for i, value in enumerate(cells)]
                    parts.append("### " + (cells[0] or "Table row") + "\n" + ". ".join(fields) + ".")
        return "\n\n".join(parts), images
