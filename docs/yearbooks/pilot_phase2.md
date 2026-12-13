# Yearbook faces: Phase 2 pilot (20 books, 1920–1940)

Status: pilot run on 2026-12-13 (owner-approved). Scripts: `scripts/yearbooks/pilot/`. Tables:
`data/yearbooks/pilot/`. Page images, OCR and crops: Hugging Face `captgouda24/newspaper-ads-data` under
`yearbooks/pilot/`. Local caches, kept, not in git: `/home/user/yb_cache/pilot/`.

The pipeline runs in stages, and every stage writes its own cache, so any stage can be re-run alone:

```
audit_sample.py → download_books.py → ocr_pages.py → page_numbers.py → structure.py → units.py
  → transcribe.py → upload_hf.py → build_tables.py → handcheck_panels.py → make_tasks.py
(run_pilot.sh chains download→structure per book; run_post.sh chains units→transcribe→crop upload)
```

<!-- RESULTS -->
