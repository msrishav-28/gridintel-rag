"""Authenticated PP-StructureV3 CPU deployment for Modal."""
import subprocess

import modal

app = modal.App("gridintel-layout-ocr")
image = (modal.Image.debian_slim(python_version="3.12")
         .apt_install("libgomp1", "libgl1", "libglib2.0-0")
         .pip_install("paddlepaddle==3.3.1", "paddleocr[doc-parser]==3.8.0", "paddlex[serving]==3.8.0"))
models = modal.Volume.from_name("gridintel-paddle-models", create_if_missing=True)


@app.function(image=image, cpu=4, memory=12288, max_containers=1, min_containers=0,
              timeout=1200, volumes={"/root/.paddlex": models})
@modal.web_server(8080, startup_timeout=1100, requires_proxy_auth=True)
def serve():
    subprocess.Popen(["paddlex", "--serve", "--pipeline", "PP-StructureV3",
                      "--device", "cpu", "--host", "0.0.0.0", "--port", "8080"])
