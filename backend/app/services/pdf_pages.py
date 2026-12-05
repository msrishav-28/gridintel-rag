"""Extract one PDF page at a time, retaining its original one-based page number."""

import math
from bisect import bisect_left
from dataclasses import dataclass

import pymupdf

from app.core.config import get_settings


@dataclass
class PageContent:
    number: int
    total: int
    text: str
    images: list
    ocr_image: bytes | None
    indic: bool


def reading_order(page):
    lines = []
    for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines", []):
            value = "".join(span["text"] for span in line["spans"]).strip()
            if value:
                lines.append((*line["bbox"], value))
    middle = page.rect.width / 2
    gap = page.rect.width * 0.015
    left = [l for l in lines if l[2] < middle - gap]
    right = [l for l in lines if l[0] > middle + gap]
    right_y = sorted(line[1] for line in right)
    columns = sum(bisect_left(right_y, line[1] + 5) > bisect_left(right_y, line[1] - 5) for line in left) >= 2
    if not columns:
        return page.get_text(sort=True).strip(), False
    ordered = []
    remaining = sorted(left + right, key=lambda l: (l[1], l[0]))
    dividers = sorted((l for l in lines if l[2] >= middle - gap and l[0] <= middle + gap), key=lambda l: l[1])
    for boundary in [*dividers, None]:
        section = [l for l in remaining if boundary is None or l[1] < boundary[1]]
        ordered.extend(l[4] for l in sorted(section, key=lambda l: (l[0] > middle, l[1], l[0])))
        remaining = remaining[len(section):]
        if boundary:
            ordered.append(boundary[4])
    return "\n".join(ordered), True


def iter_pages(content, vision, indic):
    settings = get_settings()
    with pymupdf.open(stream=content, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("Unlock the PDF before uploading it")
        seen_images = set()
        for number, page in enumerate(doc, 1):
            text, columns = reading_order(page)
            rect = page.rect
            image_info = page.get_image_info()
            lines = page.get_drawings()
            tables = page.find_tables(paths=lines).tables if lines else []
            areas = [pymupdf.Rect(i["bbox"]) & rect for i in image_info]
            native_words = page.get_text("words")
            # A heading or footer can coexist with an otherwise scanned page.
            scanned = any(
                box.get_area() > rect.get_area() * 0.20
                and sum(pymupdf.Rect(w[:4]).intersects(box) for w in native_words) < 5
                for box in areas
            )
            unreadable = "\ufffd" in text or (not text and bool(image_info or lines))
            indic_script = any("\u0900" <= c <= "\u0dff" for c in text)
            use_indic = indic and (scanned or unreadable or (indic_script and (columns or tables)))
            use_paddle = settings.PADDLE_LAYOUT_URL and (columns or tables or scanned or unreadable)
            ocr_image = None
            if use_indic or use_paddle:
                scale = min(2.5, 2500 / max(rect.width, rect.height, 1))
                ocr_image = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")
            elif scanned or unreadable:
                dpi = max(1, min(200, math.floor(72 * 2500 / max(rect.width, rect.height, 1))))
                text = page.get_text(textpage=page.get_textpage_ocr(language="eng", full=True, dpi=dpi))
                if not text.strip():
                    raise ValueError(f"OCR found no readable content on page {number}")
            if not ocr_image:
                for table in tables:
                    rows = table.extract()
                    if rows:
                        populated = [index for index in range(len(rows[0])) if any(row[index] for row in rows)]
                        for row in rows:
                            text += "\n|" + "|".join((row[index] or "").replace("\n", " ") for index in populated) + "|"
            images = []
            if vision:
                for index, info in enumerate(page.get_images(full=True)):
                    xref = info[0]
                    if xref in seen_images or min(info[2:4]) < 50:
                        continue
                    seen_images.add(xref)
                    data = doc.extract_image(xref)
                    images.append({"bytes": data["image"], "page_number": number,
                                   "image_index": index, "context_text": text[:1000]})
            yield PageContent(number, len(doc), text, images, ocr_image, use_indic)
