# Changelog

## 0.9.0

### Added
- **Report**: `GET /repos/{owner}/{repo}/report` (Markdown or JSON), a
  `report` CLI command and a **Report** page in the UI. Judge, challenges and
  improvements run once each and are rendered into a single downloadable
  document, with per-section evidence lists.
- `PROVENANCE_CORS_ORIGINS` to restrict browser origins.
- `docker-compose.yml` with backend, frontend and Ollama; Dockerfiles for both
  services.
- GitHub Actions CI (backend tests, frontend lint + build).
- 17 new tests (448 total).

### Changed
- **Renamed Northern Star → Provenance.** Environment variables are now
  `PROVENANCE_*` (was `NORTHERN_STAR_*`), the evidence DB is `provenance.db`
  (was `northern_star.db`) — re-ingest repositories or rename the file — and the
  CLI program name is `provenance`.
- CORS no longer sets `allow_credentials` (the API uses no cookies, and `*`
  combined with credentials is not a valid CORS configuration).
- `backend/requirements.txt` now lists runtime dependencies only; pytest moved
  to `backend/requirements-dev.txt`.
- `.gitignore` now ignores the real storage location (`storage/`) and `*.db`.

### Removed
- `settings.local.json` (local tooling config; now git-ignored).
- The committed, empty `storage/repos/northern_star.db`.
- Unused frontend assets (`hero.png`, `icons.svg`) and dependencies (`clsx`,
  `lucide-react`, `tailwind-merge`).
- Redundant `postcss.config.js`, `tailwind.config.js`, `autoprefixer` and
  `postcss` — Tailwind v4 runs through its Vite plugin.

## 0.8.x and earlier

Milestones, in order: M1 ingestion · M2 indexing + BM25 · M3 grounded Q&A ·
M3.1 citation hardening · M4 claim verification · M4.1 claim hardening ·
M5 project judging · M6 red-team challenges · M7 improvements ·
M7.1 architecture graph (+ Mermaid export) · M8.1 GitHub discovery ·
M8.2 trend snapshots and growth comparison. Per-stage details are in
`backend/README.md`.
