# Changelog

## Unreleased

- Preserve Cosmos snapshots taken at the same instant, serialize timeline
  updates and include saved snapshots after an interrupted timeline update.
- Publish Cosmos, Galaxy and Multiverse JSON reports one complete file at a
  time. Cosmos Timeline derives its summary from the same map, and
  Multiverse Gravity and 3D use the data from a single Multiverse map.
- Publish the quality report, refactor plan JSON and AI request by replacing
  each complete JSON file in one operation. Readers can use the existing
  report until its replacement is ready.
- Stage the complete board before `init-board --force` replaces an existing
  installation. Restore the old board after a failed publication, or retain
  and identify its recovery directory if restoration fails.
- Recheck source paths, metadata and bytes after staging file edits, so a
  detected concurrent change is not overwritten. This remains a precondition
  check, not an atomic compare-and-swap or a concurrency lock.

## 4.0.1 — 2026-12-04

- Return a failing exit status when a quality check fails.
- Reject unsupported CLI options before running commands, including an
  unsupported `--dry-run` on editing commands.
- Fix `init-board --force` and Python 3.9 scanner imports.
- Serve the local portal in read-only mode on `127.0.0.1:8765`, restricted to
  installed assets and named reports. Run editing commands in your terminal.
- Render untrusted AI and report fields as text; pin browser libraries.
- Insert docstrings using Python's AST and compile proposed Python edits.
- Require exact integer line ranges, matching original snippets and confined
  paths for AI edits. Reject overlapping changes and symlink destinations.
- Publish complete backups atomically before replacing each source file.
  Existing backups remain untouched; multi-file edits are not transactional.
- Test installed wheels on Python 3.9 and 3.12 and browser injection cases.

Migration: HTTP command execution is removed. Rebuild old AI prompts with
`interia-quality ai-prompt` to obtain the exact line-range instructions.
Review proposed changes and keep a version-control checkpoint before editing.
