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
After staging the replacement, the source path, identity, metadata and bytes
are checked again. Changes detected during preparation abort that file's edit
and leave the first backup available. These checks are not a filesystem
compare-and-swap or a lock: work in a trusted project directory and stop other
writers while applying edits. A change after the final check can still race
with the replacement.
Line ranges must be exact, inclusive positive integers in the original file;
reversed ranges, strings, booleans and fractional line numbers are rejected.
This is not a transaction across multiple files: an I/O failure during writes
can leave earlier files updated. Keep your changes in version control and
review the diff. Syntax validation does not establish semantic correctness.

`refactor-apply` locates function bodies using Python's AST, preserves multiline
signatures and validates the resulting code before replacement. Backups use
`.interia-refactor-backup`; AI backups use `.interia-ai-backup`.

`init-board --force` copies all new assets into a sibling staging directory
before moving the old board. A failed copy leaves the old board untouched. A
failed publication attempts to restore the previous directory; if restoration
also fails, the command returns a failure and prints the retained recovery
path ending in `previous`. Do not delete that directory until it is recovered.
This two-rename directory swap is not a crash-atomic transaction: interruption
between renames can leave the old board under `.interia-board-*/previous`.
Do not run simultaneous board installations or modify the board while installing.
