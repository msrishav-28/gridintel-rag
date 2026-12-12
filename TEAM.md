# Team development guide

Treat public end-to-end release as pending. Use synthetic documents for local acceptance, preserve the no-paid-hosting decision and consult the [current release gates](docs/engagement/STATUS.md) before deployment.


Use the [setup and hosting guide](README.md) for configuration and the [audit ledger](docs/engagement/LEDGER.md) for release evidence.

Backend changes affecting access, ingestion or retrieval should pass the backend regression suite. Check that a failed replacement leaves the prior document searchable. Changes to Convex require synchronization with the private staging deployment. Chat histories belong to individual identities. All admitted users share the document library.

Frontend changes should pass lint and the production build. Use a personal reader and a separate administrator for browser acceptance. Keep the Convex admin credential, provider keys and maintenance key outside browser configuration.

Before release, run the private staging journey, including the last-page citation and absent-answer checks. Use synthetic documents for third-party OCR acceptance and obtain permission before sending confidential material. The owner controls production deployment.
