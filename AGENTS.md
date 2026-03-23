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
   - no newly introduced `??`, `???`, or obvious garbled Chinese remains
4. Do not claim a fix is complete until the file is re-read from disk and checked.
5. For scraper/log text, preserve readable Chinese in:
   - logs
   - regex literals containing Chinese words
   - comments
   - exception messages

## Required Verification

After editing files with Chinese text, run all of the following:

1. Encoding check
2. BOM check
3. Search for `??`, `???`, and common mojibake in edited files
4. Syntax check if the file is code

## Response Rule

If any of the above checks fail, report failure directly and continue fixing. Do not say it is done.
