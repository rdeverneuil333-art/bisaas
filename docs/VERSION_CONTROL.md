# Version control workflow

## Branches

| Branch | Purpose |
|---|---|
| `main` | Active development |
| `backup/current-build` | GitHub backup mirror (pushed from local `main`) |

## Releases

1. Update `VERSION` and `CHANGELOG.md`
2. Bump `frontend/package.json` version to match
3. Commit and push
4. Tag the release:

```bash
git tag -a v0.2.0 -m "Release 0.2.0"
git push origin v0.2.0
git push origin main:backup/current-build
```

## CI

GitHub Actions runs on push/PR to `main` and `backup/current-build`:
- Backend integration tests
- Frontend production build

## In-app config versioning

Saved **reports** and **dashboards** record a revision on every save. Users can view and restore prior versions from the builder sidebar.
