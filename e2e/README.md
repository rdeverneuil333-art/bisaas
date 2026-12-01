# End-to-end browser tests

Playwright tests that drive the real web app in Chromium against a running stack with the
seeded demo tenant. They cover sign-in (including MFA enrolment and challenge), the executive
overview, live operations and wallboard, the report builder (save, run, CSV/XLSX/PDF export,
delete), connectors, admin pages and role redirects, and the AI assistant without an AI key.

## Run locally

1. Start the stack and seed it (see `setup/run-bisaas-locally.md` or the README):
   `docker compose up -d --build` then `docker compose exec backend python backend/seed.py`.
2. Install and run:
   ```
   cd e2e
   npm ci
   npx playwright install chromium
   npx playwright test
   ```

Settings (environment variables): `E2E_BASE_URL` (default `http://localhost:3000`),
`E2E_API_URL` (default `http://localhost:8000/api/v1`), `E2E_PASSWORD` (demo password),
`E2E_AI_CONFIGURED=1` to skip the "no AI provider" assertion when a key is set.

## Notes

- Tests run on one worker: they share one tenant, and the API limits each user to 60 requests per minute.
- Tests create uniquely named reports, business units and connectors and remove or deactivate them.
  The MFA test enables MFA for `super@ccpulse.io` and disables it again afterwards.
- A test fails if the page throws an uncaught error or any API call returns a 5xx.
- Tests marked `test.fail()` document confirmed bugs. They pass while the bug exists and turn red
  once it is fixed: then delete the `test.fail()` line.
