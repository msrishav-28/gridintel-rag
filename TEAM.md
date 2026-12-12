# Developer guide

Start with [local setup](docs/SETUP.md) and the [architecture](docs/ARCHITECTURE.md). The UI is in [frontend/src](frontend/src), database functions in [frontend/convex](frontend/convex), API and ingestion code in [backend/app](backend/app), and regression fixtures in [backend/tests](backend/tests).

## Check a change

From `frontend`, run the browser and Convex checks separately.

```sh
npm ci
npm run lint
npm run build
npx tsc --noEmit -p convex/tsconfig.json
npm audit
```

From `backend`, using the configured Python environment and English Tesseract data, run the regression suite.

```sh
python -m unittest discover -s tests
```

The [CI workflow](.github/workflows/checks.yml) builds the root Dockerfile, checks native dependencies as the service user, serves the bundled UI, and exercises an authenticated binary Word upload against disposable Convex. It verifies the answers and the table rows supporting them.

## Review a change

- **Access or settings** — use separate reader and administrator identities. Check permitted actions, private chat history and whether saved preferences survive reload.
- **Ingestion or search** — supply a synthetic fixture with a known answer. Check the cited passage, a question with no answer, duplicate handling and recovery after interruption.
- **Storage** — synchronize changed Convex functions to a private staging project. Verify that a failed rebuild preserves the previous searchable index.
- **Delivery** — record the revision, environment, commands and results in the pull request. Use the [release record](docs/engagement/STATUS.md) for verified milestones and the [production plan](docs/engagement/PRODUCTION_PLAN.md) for outstanding acceptance criteria.
