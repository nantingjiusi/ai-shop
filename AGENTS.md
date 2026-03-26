# AGENTS.md

## Hard Rules

1. All edited text files must be saved as `UTF-8` without BOM.
2. Chinese text must remain Chinese. Do not replace Chinese with:
   - `?`
   - mojibake / garbled text
   - ASCII placeholders
   - English temporary text unless the file was already English-only
3. Before finishing any edit that touches Chinese strings, verify:
   - file encoding is `UTF-8`
   - file has no BOM
   - no newly introduced repeated question marks or obvious garbled Chinese remains
4. Do not claim a fix is complete until the file is re-read from disk and checked.
5. For scraper/log text, preserve readable Chinese in:
   - logs
   - regex literals containing Chinese words
   - comments
   - exception messages
6. This repository has had repeated corruption where Chinese UI text was overwritten with question marks. Treat that as a release-blocking defect:
   - do not bulk-rewrite Chinese-heavy files through shell text replacement unless the file is re-opened and checked after write
   - prefer precise patches for Vue/Python/JSON files containing Chinese
   - if a file shows any question-mark corruption after an edit, keep fixing before doing anything else
7. Do not use `git checkout`, `git restore`, `git show > file`, or any other Git-based file overwrite/recovery on user work files unless the user explicitly approves it first.
8. If Git is used with user approval to inspect history, do not write historical content back into workspace files through shell redirection. Prefer explicit UTF-8 writes and re-open the file for verification.
9. Any command or tool usage that reads, writes, rewrites, patches, creates, appends, or otherwise touches repository text files must preserve `UTF-8` semantics end to end.
10. Any text file write must be performed as `UTF-8` without BOM. Do not rely on shell defaults, console code pages, locale defaults, redirected command output, or editor defaults for encoding.
11. Before any file-touching command that could implicitly transcode text, stop and choose an explicitly `UTF-8`-safe method instead.
12. If a file already contains mojibake or garbled Chinese, do not spread that corruption to new lines or helper code while making unrelated changes.
13. For Chinese-heavy files, prefer precise in-place patches over bulk rewriting the whole file into memory unless explicitly required for a targeted repair.

## Required Verification

After editing files with Chinese text, run all of the following:

1. Encoding check
2. BOM check
3. Search for repeated question marks and common mojibake in edited files
4. Syntax check if the file is code
5. Confirm any file-touching command in this turn used an explicitly UTF-8-safe path

## Response Rule

If any of the above checks fail, report failure directly and continue fixing. Do not say it is done.
