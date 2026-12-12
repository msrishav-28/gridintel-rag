# Architecture and data flow

The React frontend calls FastAPI for application data. FastAPI checks personal tokens and roles before accessing the shared library or a user's chat. The Convex functions live under [frontend/convex](../frontend/convex), while the privileged credential belongs on the backend.

```mermaid
flowchart LR
    UI[React browser client] --> API[FastAPI]
    API --> C[(Convex records and originals)]
    API --> L[(LanceDB search index)]
    API --> M[Local inference models]
    API --> P[Optional remote generation or OCR]
```

## From source to answer

```mermaid
flowchart TD
    A[Administrator submits file or URL] --> B[Validate and record ingestion job]
    B --> C[Extract ordered text and source locations]
    C --> D[Chunk and embed passages]
    D --> E[Publish document index in LanceDB]
    E --> F[Finalize document and job in Convex]
    Q[Reader asks a question] --> R[Retrieve and rerank passages]
    E --> R
    R --> S[Answer from evidence or report insufficient evidence]
    S --> T[Save exchange and citations in the user's chat]
```

Convex holds uploaded originals, document metadata, jobs, settings and chat records. LanceDB is an embedded index on the backend volume. Keep one backend replica so indexing, retrieval and recovery operate on the same files. Reindexing from surviving originals can rebuild a derived index. A lost Convex deployment requires its own backup.

PDF extraction retains one-based page numbers. Native layout processing handles digital text, columns and ruled tables. Tesseract handles English scans. Optional layout OCR and Indic OCR have separate runtime and data-sharing requirements. LibreOffice converts binary Word files so that table rows can retain their header and value associations.

Published chunks carry the ingestion job ID. On startup the backend inspects the index before retrying unfinished jobs. While running it reconciles published jobs and pending deletions every 30 seconds. Deleting a document during active ingestion returns HTTP 409. See [operations](OPERATIONS.md) for capacity and restore checks.
