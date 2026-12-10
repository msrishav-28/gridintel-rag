"""Exercise the HTTP upload, storage, indexing and local answer paths in the hosted runner."""
import os
from pathlib import Path
import subprocess
import tempfile
import time

import httpx
from docx import Document


def binary_fixture(directory):
    name = "Cabinet register"
    word = Document()
    word.add_heading(name, 1)
    table = word.add_table(rows=3, cols=2)
    for row, values in zip(table.rows, [
        ("Cabinet", "Color"), ("Workshop cabinet", "Amber"), ("Training cabinet", "Violet")
    ], strict=True):
        for cell, value in zip(row.cells, values, strict=True):
            cell.text = value
    original = directory / (name + ".docx")
    word.save(original)
    subprocess.run(["soffice", "-env:UserInstallation=" + (directory / "profile").as_uri(),
                    "--headless", "--convert-to", "doc:MS Word 97", "--outdir", str(directory),
                    str(original)], check=True, timeout=60)
    result = original.with_suffix(".doc")
    assert result.read_bytes().startswith(bytes.fromhex("d0cf11e0"))
    return result


def main():
    url = "http://127.0.0.1:8000/api/v1"
    with tempfile.TemporaryDirectory() as tmp, httpx.Client(
        base_url=url, headers={"Authorization": "Bearer " + os.environ["DOC_TEST_TOKEN"]}, timeout=900
    ) as client:
        source = binary_fixture(Path(tmp))
        with source.open("rb") as stream:
            upload = client.post("/documents/upload", files={"file": (source.name, stream, "application/msword")})
        assert upload.status_code == 202, upload.text
        document = upload.json()
        deadline = time.monotonic() + 900
        while time.monotonic() < deadline:
            job = client.get("/jobs/" + document["job_id"])
            job.raise_for_status()
            status = job.json()["status"]
            if status == "done":
                break
            assert status != "failed", job.text
            time.sleep(2)
        else:
            raise TimeoutError("Word indexing did not complete")
        for cabinet, expected, other in [("training", "violet", "amber"), ("workshop", "amber", "violet")]:
            result = client.post("/query", json={"query": f"What color is the {cabinet} cabinet?",
                                 "filters": {"doc_ids": [document["doc_id"]]}})
            result.raise_for_status()
            payload = result.json()
            answer = payload["answer"].split("[Source:", 1)[0].lower()
            assert expected in answer and other not in answer, payload
            assert payload["llm_provider"].startswith("local:"), payload
            citation, = payload["citations"]
            assert citation["docId"] == document["doc_id"] and citation["docName"] == source.name, citation
            excerpt = citation["chunkPreview"].lower()
            assert cabinet in excerpt and expected in excerpt and other not in excerpt, citation
            print(f"PASS uploaded binary DOC: {cabinet} -> {answer.strip()}, cited correct row", flush=True)


if __name__ == "__main__":
    main()
