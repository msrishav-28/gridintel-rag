"""Run from backend against an explicitly designated private development database."""

import io
import hashlib
import json
import os
import secrets
import socket
import tempfile
import threading
import time
from pathlib import Path
from uuid import uuid4

import pymupdf
import uvicorn
from playwright.sync_api import sync_playwright


def main():
    if not os.getenv("STAGING_CONVEX_URL") or os.environ.get("CONVEX_URL") != os.environ["STAGING_CONVEX_URL"]:
        raise SystemExit("Select the synthetic staging database explicitly.")
    token = secrets.token_urlsafe(32)
    user = "synthetic-" + uuid4().hex
    reader = secrets.token_urlsafe(32)
    os.environ["ACCESS_TOKENS"] = json.dumps({
        hashlib.sha256(token.encode()).hexdigest(): [user, "administrator"],
        hashlib.sha256(reader.encode()).hexdigest(): [user + "-reader", "reader"],
    })
    os.environ["STATIC_DIR"] = str(Path("../frontend/dist").resolve())
    with tempfile.TemporaryDirectory() as directory:
        os.environ["LANCEDB_PATH"] = directory
        from app.main import app
        if os.environ.get("SMOKE_RECOVERY"):
            from app.services.convex_service import get_convex_service
            from app.core.exceptions import ServiceUnavailableError
            service = get_convex_service()
            finish, remove = service.finish_index, service.delete_document
            faults = set()

            async def interrupt_finish(doc_id, job_id, chunks, images):
                if "finish" not in faults:
                    faults.add("finish")
                    raise ServiceUnavailableError("Synthetic interruption after index publication")
                return await finish(doc_id, job_id, chunks, images)

            async def interrupt_remove(doc_id):
                if "deletion" not in faults:
                    faults.add("deletion")
                    raise ServiceUnavailableError("Synthetic interruption after vector deletion")
                return await remove(doc_id)

            service.finish_index = interrupt_finish
            service.delete_document = interrupt_remove


        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            url = f"http://127.0.0.1:{listener.getsockname()[1]}"
            server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
            thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
            thread.start()
            try:
                for _ in range(200):
                    if server.started:
                        break
                    time.sleep(0.1)
                with sync_playwright() as driver:
                    browser = driver.chromium.launch(channel=os.getenv("TEST_BROWSER_CHANNEL") or None)
                    page = browser.new_page()
                    page.set_default_timeout(600000)
                    page.goto(url)
                    page.get_by_label("Personal access token").fill(token)
                    page.get_by_role("button", name="Sign in").click()
                    page.goto(url + "/knowledge-base")
                    name = user + ".pdf"
                    with pymupdf.open() as pdf:
                        page_count = int(os.environ.get("SMOKE_PDF_PAGES", "2"))
                        for index in range(1, page_count):
                            pdf.new_page().insert_text((50, 50), f"Synthetic inventory sheet {index}. {user}")
                        last = pdf.new_page()
                        if os.environ.get("SMOKE_SCAN"):
                            from PIL import Image, ImageDraw
                            image = Image.new("RGB", (1000, 550), "white")
                            draw = ImageDraw.Draw(image)
                            draw.text((30, 80), "The training cabinet is violet.", fill="black", font_size=40)
                            png = io.BytesIO()
                            image.save(png, "PNG")
                            last.insert_image(pymupdf.Rect(25, 100, 560, 460), stream=png.getvalue())
                            last.insert_text((45, 760), str(page_count))
                        else:
                            last.insert_text((50, 50), "The training cabinet is violet.")
                        data = pdf.tobytes()
                    ingestion_start = time.monotonic()
                    page.locator('input[type=file]').set_input_files({"name": name, "mimeType": "application/pdf", "buffer": data})
                    page.get_by_text("Done", exact=True).first.wait_for()
                    print(f"PASS {page_count} PDF pages, {len(data)} bytes, indexed in {time.monotonic()-ingestion_start:.1f}s", flush=True)
                    page.goto(url + "/chat")
                    question = "What color is the training cabinet?"
                    page.locator("textarea").fill(question)
                    with page.expect_response(lambda r: r.url.endswith("/query"), timeout=180000) as response:
                        page.locator("textarea").press("Enter")
                    result = response.value.json()
                    assert response.value.ok and "violet" in result["answer"].lower(), result.get("error_code")
                    assert any(c["pageNumber"] == page_count and c["docName"] == name for c in result["citations"])
                    page.locator("summary").first.click()
                    page.get_by_text(f"Page {page_count}", exact=True).first.wait_for()
                    page.reload()
                    page.get_by_text(question, exact=True).last.wait_for()
                    page.locator("summary").first.wait_for()
                    print("PASS grounded answer, last-page citation and persisted chat via " + result["llm_provider"], flush=True)
                    page.locator("textarea").fill("What is the launch date of the lunar expedition?")
                    with page.expect_response(lambda r: r.url.endswith("/query")) as response:
                        page.locator("textarea").press("Enter")
                    absent = response.value.json()
                    assert "enough information" in absent["answer"] and absent["citations"] == []
                    api = url + "/api/v1"
                    headers = {"Authorization": "Bearer " + token}
                    other = {"Authorization": "Bearer " + reader}
                    assert page.request.get(api + "/documents").status == 401
                    assert page.request.get(api + "/chat/sessions", headers=other).json() == []
                    assert page.request.post(api + "/settings", headers=other, data={}).status == 403
                    conversation = api + "/chat/sessions/" + result["session_id"]
                    assert page.request.get(conversation + "/messages", headers=other).status == 404
                    assert page.request.delete(conversation, headers=other).status == 404
                    assert page.request.get(conversation + "/messages", headers=headers).ok
                    first = page.request.get(api + "/documents/page?limit=1", headers=headers).json()
                    assert len(first["documents"]) == 1
                    if first["nextCursor"]:
                        following = page.request.get(api + "/documents/page", headers=headers,
                            params={"limit": 1, "cursor": first["nextCursor"]}).json()
                        assert all(d["docId"] != first["documents"][0]["docId"] for d in following["documents"])
                    prefs = page.request.get(api + "/settings", headers=headers).json()
                    assert page.request.post(api + "/settings", headers=headers, data={"embeddingModel": "other"}).status == 422
                    assert page.request.get(api + "/settings", headers=headers).json() == prefs
                    print("PASS private session lookup/deletion, cursor paging and immutable embedding settings", flush=True)
                    if os.getenv("STRESS_USERS"):
                        from concurrent.futures import ThreadPoolExecutor
                        import httpx
                        users = int(os.environ["STRESS_USERS"])
                        def workload(index):
                            started = time.monotonic()
                            with httpx.Client(headers=headers, timeout=180) as client:
                                response = client.get(api + "/documents")
                                response.raise_for_status()
                                response = client.post(api + "/query", json={"query": question})
                                response.raise_for_status()
                                payload = response.json()
                                assert "violet" in payload["answer"].lower()
                                assert any(c["pageNumber"] == page_count for c in payload["citations"])
                            return time.monotonic() - started
                        with ThreadPoolExecutor(max_workers=users) as pool:
                            durations = sorted(pool.map(workload, range(users * 3)))
                        print(f"PASS {len(durations)} concurrent-workload queries, {users} clients, "
                              f"median {durations[len(durations)//2]:.2f}s, max {max(durations):.2f}s", flush=True)
                    print("PASS absent fact, anonymous and reader permission checks", flush=True)
                    from docx import Document
                    word = Document()
                    word.add_paragraph("Synthetic workshop instructions " + user)
                    contents = io.BytesIO()
                    word.save(contents)
                    def wait_job(submission):
                        assert submission.status == 202, submission.status
                        job = submission.json()
                        for _ in range(90):
                            status = page.request.get(api + "/jobs/" + job["job_id"], headers=headers).json()
                            if status["status"] == "done":
                                return job["doc_id"]
                            assert status["status"] != "failed", status.get("errorMessage")
                            time.sleep(1)
                        raise AssertionError("Ingestion did not complete")
                    for suffix, body in [("docx", contents.getvalue()), ("txt", ("Synthetic workshop " + user).encode())]:
                        item = {"name": user + "." + suffix, "mimeType": "application/octet-stream", "buffer": body}
                        doc = wait_job(page.request.post(api + "/documents/upload", headers=headers, multipart={"file": item}))
                        assert page.request.post(api + "/documents/upload", headers=headers, multipart={"file": item}).status == 409
                        deleted = page.request.delete(api + "/documents/" + doc, headers=headers)
                        if os.getenv("SMOKE_RECOVERY") and suffix == "docx":
                            assert deleted.status == 503, deleted.status
                            for _ in range(75):
                                listed = page.request.get(api + "/documents", headers=headers).json()
                                if not any(d["docId"] == doc for d in listed):
                                    break
                                time.sleep(1)
                            else:
                                raise AssertionError("Interrupted deletion was not recovered")
                            assert faults == {"finish", "deletion"}
                            print("PASS interrupted publication and deletion recovered", flush=True)
                        else:
                            assert deleted.ok, deleted.status
                    print("PASS Word and text ingestion, duplicate detection and deletion", flush=True)
                    wait_job(page.request.post(api + "/documents/upload-url", headers=headers, data={"url": os.environ.get("SMOKE_PUBLIC_URL", "https://example.com/")}))
                    print("PASS public web ingestion", flush=True)
                    browser.close()
            finally:
                server.should_exit = True
                thread.join(15)


if __name__ == "__main__":
    main()
