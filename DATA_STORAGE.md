# Data Storage Rules for Claude

**Read this before downloading, generating, or processing any data.**

These rules exist because downloaded data has been lost repeatedly. Nothing
in this file is optional.

---

## 1. The core fact: the machine forgets

Claude Code cloud sessions run in a **temporary container**. The repository is
cloned fresh when the session starts, and the container is **deleted** after
a period of inactivity or when the session ends. When it goes, everything on
its disk goes with it:

- files you downloaded
- files you generated (CSVs, `.dta`, figures, model outputs)
- the scratchpad, `/tmp`, `~/`, caches, installed packages
- commits you made but **did not push**

**Only data stored off the machine survives.** "I saved it to disk" means
nothing here. "It's pushed to GitHub" or "it's uploaded to Hugging Face"
counts as saved.

---

## 2. Rules (follow every time)

1. **Persist right after every download or meaningful output.** Don't wait
   for the end of the session. Commit and push (or upload) as soon as a
   dataset lands or a processing step finishes. Sessions can be reclaimed
   without warning.
2. **Pick the storage location by size** (see section 3) *before* you
   download, not after.
3. **Never end a turn with unsaved data.** Before saying a task is done, run:
   ```bash
   git status            # must be clean (or only intentionally ignored files)
   git log origin/$(git branch --show-current)..HEAD   # must print nothing
   ```
   and confirm that anything too large for git was uploaded (section 3).
   If something is unsaved, say so plainly in the final message, with the file
   names.
4. **Always make data reproducible.** Every dataset must have either
   (a) a committed copy, or (b) a committed script that re-downloads it,
   plus an entry in `data/MANIFEST.md` (source URL, date retrieved, size, and
   SHA-256 checksum). Preferably both.
5. **Never put data only in the scratchpad, `/tmp`, or a home directory.**
   Those are for throwaway intermediate files.
6. **Check `.gitignore` before relying on a commit.** If a pattern matches
   your file, `git add` silently skips it. Use `git add -f` on purpose, or
   store the file elsewhere. Run `git status --ignored` to see what's being
   left behind.
7. **Never commit secrets** (API keys, `.env`, tokens), even in a private repo.
8. **Report where the data lives.** At the end of any data task, list each
   dataset and its permanent location (repo path + branch, or HF dataset URL).

---

## 3. Where to store what

| Size per file | Where | How |
|---|---|---|
| **< 50 MB** | The GitHub repo | Commit normally and push. |
| **50–100 MB** | GitHub repo, compressed if possible | `gzip`/`zip` it first (CSVs usually shrink 5–10x). GitHub warns above 50 MB. |
| **> 100 MB** (or the repo total gets past ~1 GB) | **Hugging Face dataset repo** (this project's, `captgouda24/newspaper-ads-data`, is **public**) | GitHub **rejects files over 100 MB**, so the push fails. Upload to HF instead (below) and commit a pointer in `data/MANIFEST.md`. |
| Public data that's easy to re-download (e.g. SSA `names.zip`) | Don't need to store it | Commit the download script + checksum in `MANIFEST.md`. Optionally also upload to HF so a dead link can't break the project. |
| Final outputs (tables, figures, write-ups) | GitHub repo | Always commit these. They're small and they're what matters. |

### Hugging Face (for large files)

In these sessions, `huggingface.co` is already connected and authenticated
(account: `captgouda24`). No API key is needed; the proxy adds it.

**This project's dataset `captgouda24/newspaper-ads-data` is public** (since 2026-12-06). Anything uploaded there
can be downloaded by anyone. Upload only redistributable material and record its source and licence in the
dataset card (`README.md` in the dataset) as well as in `data/MANIFEST.md`. Public storage on a free account is
best-effort, usually up to about 5 TB for useful datasets ([storage limits](https://huggingface.co/docs/hub/storage-limits));
private storage is only 100 GB. Never upload secrets or material whose terms forbid redistribution: ask the owner.

**Sanborn fire insurance maps have their own public dataset, `captgouda24/sanborn-maps`** (manifest, sheet images,
offset index, and later georeferencing / footprints / labels; moved there 2026-12-11). Don't put Sanborn data in
`newspaper-ads-data`; see `notes/sanborn_staging.md`.

```bash
pip install -q huggingface_hub
```

```python
from huggingface_hub import HfApi
api = HfApi(token="dummy")   # the proxy replaces the token
repo = "captgouda24/newspaper-ads-data"
api.create_repo(repo, repo_type="dataset", exist_ok=True)   # already exists, public
api.upload_folder(folder_path="data/raw", path_in_repo="raw",
                  repo_id=repo, repo_type="dataset")
```

To get it back in a later session:

```python
from huggingface_hub import snapshot_download
snapshot_download("captgouda24/newspaper-ads-data", repo_type="dataset",
                  local_dir="data", token="dummy")
```

After uploading, add the HF URL to `data/MANIFEST.md` and commit that.

### Google Drive

Drive is connected, but only for documents and small files. It isn't a good
place for bulk data from the container. Use Hugging Face for that.

---

## 4. The branch trap (read this too)

Claude cloud sessions commit to a working branch such as `claude/<something>`,
**not `main`**. A **new session clones `main` by default**. So data pushed
only to a `claude/...` branch is safe on GitHub, but the next session
**won't see it** and may wrongly conclude it was deleted.

- At the end of a data task, tell the user which branch holds the data and
  recommend merging it into `main` (by pull request) so future sessions start
  with it.
- At the **start** of a session, if expected data is missing, check other
  branches before re-downloading anything:
  ```bash
  git fetch origin
  git branch -r
  git log --all --oneline -- data/
  ```
  Then `git checkout origin/<branch> -- data/` to bring it in.

---

## 5. Start-of-session checklist

1. Read this file and `data/MANIFEST.md` (if present).
2. Check whether the data already exists: in the working tree, on other
   branches (section 4), or on Hugging Face (`captgouda24/*-data`).
3. Only download what's actually missing.

## 6. End-of-session checklist

1. Everything under 100 MB is committed **and pushed**.
2. Everything over 100 MB is on Hugging Face, with the URL in `MANIFEST.md`.
3. `data/MANIFEST.md` is updated and pushed.
4. The final message lists each dataset's permanent location and the branch,
   and says whether a merge to `main` is still needed.

---

## 7. Optional: automatic re-download on every new session

The cloud environment can run a **setup script** each time a new container
starts (environment menu in the session title bar, then **Edit**, then
**Setup script**). It can re-fetch data automatically, for example:

```bash
if [ -d newspaper-scans ]; then
  (cd newspaper-scans && python3 scripts/download_ssa.py)
fi
```

This only works for public data or data the script can reach. The script
can't read the environment's saved secrets.
