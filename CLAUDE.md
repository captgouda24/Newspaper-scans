# Instructions for Claude

## Data storage: MANDATORY

**Before downloading, generating, or processing any data, read
[`DATA_STORAGE.md`](DATA_STORAGE.md) and follow it.**

The short version:

- This machine is temporary. Anything not pushed to GitHub or uploaded to
  Hugging Face **will be deleted** when the session goes idle.
- Commit and push **right after** each download or processing step, not at the end.
- Files over 100 MB: upload to a private Hugging Face dataset repo
  (`captgouda24/<project>-data`; huggingface.co is already authenticated here).
  GitHub rejects them.
- Record every dataset in `data/MANIFEST.md` (source, date, size, checksum,
  location).
- Never finish a turn with unpushed data. End every data task by listing where
  each dataset permanently lives and which branch holds it.
- New sessions clone `main`. If data seems missing, check other branches
  (`git fetch origin && git log --all --oneline -- data/`) before re-downloading.
