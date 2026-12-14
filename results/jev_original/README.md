# Immutable JEV-era snapshot (created 2026-11-24, before the Clef extension)

- `project_snapshot/` is a byte-for-byte copy of results/, results_reported_2026-11-11/, src/, experiments/, data/, docs/, paper/, scripts/, tests/ as they were before any Clef work.
- `CHECKSUMS.sha256` lists SHA-256 for every file, relative to `project_snapshot/`. Verify with:
  `cd results/jev_original/project_snapshot && sha256sum -c --quiet ../CHECKSUMS.sha256`
  Run the same file from the project root to confirm the live originals are unchanged.
- An additional verified tarball lives outside the project: `../StateGuard_backup_pre_clef_2026-11-24/` (tar + its SHA-256 + per-file checksums). The `.env` secret and `.venv` are excluded.
- All files here are marked read-only. Do not edit.
