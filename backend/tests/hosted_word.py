"""Exercise the HTTP upload, storage, indexing and local answer paths in the hosted runner."""
import os
from pathlib import Path
import time

import httpx


def main():
    url = "http://127.0.0.1:8000/api/v1"
    with httpx.Client(
        base_url=url, headers={"Authorization": "Bearer " + os.environ["DOC_TEST_TOKEN"]}, timeout=900
    ) as client:
        source = Path(__file__).parent / "fixtures" / "cabinet-register.doc"
        assert source.read_bytes().startswith(bytes.fromhex("d0cf11e0"))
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
