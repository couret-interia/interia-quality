# Local portal and file edits

The portal binds to `127.0.0.1:8765` and is read-only. It serves installed
board assets and named JSON reports. It does not expose the working tree,
list directories or run commands from HTTP requests. Run modifying commands
explicitly in your terminal. Start it again after changing project directories.
The report files themselves can contain project information.

AI preview fields are displayed as text. Optional board libraries have fixed
CDN versions; they remain third-party dependencies loaded by the browser.

`ai-apply` accepts existing, relative project files only, rejects traversal,
symlinks, overlapping edits and stale snippets, and validates Python syntax.
All proposed edits are prepared before any write. Each file is replaced
atomically after creating its first backup; an existing backup is preserved.
Backups are fully written and flushed before atomic publication. If the
filesystem cannot create the backup safely, the edit fails without replacement.
Line ranges must be exact, inclusive positive integers in the original file;
reversed ranges, strings, booleans and fractional line numbers are rejected.
This is not a transaction across multiple files: an I/O failure during writes
can leave earlier files updated. Keep your changes in version control and
review the diff. Syntax validation does not establish semantic correctness.

`refactor-apply` locates function bodies using Python's AST, preserves multiline
signatures and validates the resulting code before replacement. Backups use
`.interia-refactor-backup`; AI backups use `.interia-ai-backup`.
