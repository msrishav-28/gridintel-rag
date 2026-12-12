# Using SmartOps

Sign in with the personal access token supplied by your administrator. Every admitted reader can search every document in the library. Your chat sessions belong to your identity. Only upload material everyone in that library may read.

## Ask a question

1. Open **Home** to see recent documents, or **Knowledge Base** to browse the library.
2. Open **Chat** and choose a session or start a new one. Include the name of the item, row or procedure you want to know about.
3. Expand **Sources** below the answer. Compare the quoted passage with the answer. PDF citations include a page number when available. Web citations can link back to the source.
4. Reopen the conversation from **Sessions** to see its history. If the evidence is insufficient, check that the source finished indexing and try a question using the document's own terminology.

## Add a source as an administrator

In **Knowledge Base**, drop a PDF, DOCX, legacy DOC or TXT file into the upload area. For a public web page, enter its address under **Ingest URL**. Watch **Ingestion Jobs** until processing completes before asking about the new source. The default file limit is 150 MB. Scans can take longer than digital text.

For a first check, upload the [sample Word register](../backend/tests/fixtures/cabinet-register.doc). Ask “What colour is listed for the training cabinet?” Expect **Violet**. Then ask about the workshop cabinet and expect **Amber**. Check the source excerpt for the cabinet name as well as its colour.

## Choose how content is processed

The local reader answers from retrieved passages. A configured remote generation provider receives passages used to answer the question. An administrator can review shared configuration and health in **Settings**. For Indic scans, selecting Sarvam on upload sends selected page images to that service when the operator has enabled it. Check permission to share the material first.

| Symptom | What to check |
| --- | --- |
| Sign-in screen loads but the token fails | Ask the operator to confirm the API is online, the token is current and the frontend points to that API. |
| Upload controls are missing | A reader can ask questions. An administrator must add new material. |
| A job failed | Read its status, check file format and size, and ask the operator about OCR availability before retrying. |
| The service is busy | Wait for capacity before retrying. Check the job list before resubmitting a file. |
