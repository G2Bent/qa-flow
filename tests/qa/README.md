# QA Test Data

This directory stores reviewable QA test data references used across manual QA,
E2E and API validation.

## Structure

- `index.md`
  - Entry point for locating accounts, credentials, datasets, and environments.
- `accounts/`
  - Test account records grouped by module or role.
- `services/`
  - Service-side records such as API keys, tenant info, and capability notes.
- `environments/`
  - Environment-level routing notes and available assets.

## Rules

- Keep one document focused on one object type.
- Each record should include purpose, scope, and last verification status.
- When real test data is added later, link it from `index.md` so QA can find it quickly.
