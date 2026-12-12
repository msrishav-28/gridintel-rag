# Release status

**12 December 2026** · Paid Railway hosting is on hold. The Vercel frontend serves sign-in. Public upload and chat require a connected, persistent FastAPI backend. A local demonstration uses the existing stack. [Hosted frontend](https://gridintel-smartops.vercel.app) · [Local setup](../SETUP.md)

## Verified milestones

| Environment | Evidence |
| --- | --- |
| Hosted Linux CI | The production image built, served the UI and passed native runtime checks. An authenticated upload of a genuine Word 97 register returned **Violet** for the training cabinet and **Amber** for the workshop cabinet, each citing the correct row. Frontend and backend checks passed. [Hosted run](https://github.com/msrishav-28/gridintel-rag/actions/runs/48816018923) |
| Private staging | A 200-page digital PDF indexed in 163.4 seconds and returned an answer citing page 200. Separate fixtures exercised English scans, columns and tables. Word, TXT, public URL ingestion, duplicates, removal, absent-answer handling and chat reload were exercised. A second identity could neither read nor delete another user's conversation. |
| Recovery exercises | Reconciliation recovered an interrupted publication and completed a pending deletion. A synthetic UTF-16 original retained its hash, and two reindexes produced one retrievable passage. |
| Short warm load test | Four clients completed 12 list-and-query pairs with 7.42 s median and 12.45 s maximum latency. Eight completed 24 pairs with 18.30 s median and 30.38 s maximum. The workload reused one identity and repeated questions. |

## Remaining release gates

- Deploy a single persistent backend with sufficient memory and test sign-in, upload, cited answers and restart on the intended host. Staging exceeded 2 GB of working memory.
- Measure sustained mixed-user load, cold starts, disk consumption and latency on target hardware.
- Rehearse a full authoritative backup restore and rollback. The existing recovery exercise started with a surviving Convex source.
- Validate representative long scanned manuals and live Paddle or Sarvam results before enabling those routes. Review provider permissions, budgets and parser/model distribution terms for the release.

Use the [operations guide](../OPERATIONS.md) to configure the service and the [production plan](PRODUCTION_PLAN.md) to work through acceptance. The [audit ledger](LEDGER.md) records the original findings at the baseline revision.
