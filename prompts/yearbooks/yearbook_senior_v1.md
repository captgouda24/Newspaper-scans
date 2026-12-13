# Prompt (DRAFT, not registered in any queue): transcribe senior portraits from one US high-school yearbook (1920–1940)

Status: draft written for the Phase 2 pilot (docs/yearbooks/pilot_phase2.md). Not a live task type; do not claim
or submit it through `scripts/queue.py` until the owner opens a `yearbook_seniors` type in `work/types/`.

Output: one JSON file per task, valid against `prompts/yearbooks/yearbook_senior_v1.schema.json`.

## What a task is
One task is a block of senior-portrait pages from one yearbook (normally 5–20 pages). For every portrait the
pipeline has already found, the task's `params.json` lists a **unit**:

- `unit_id` (e.g. `LHSAnnual1925_L0031_U02`), `leaf` (image index in the scan), `printed_page` (or null),
  `layout` (see below), `face_bbox` (pixels on the full page) and `ocr_hint` (the Internet Archive's OCR of the
  region the pipeline thinks is this person's caption: noisy, use it only to find words);
- `unit_image`: one image holding the portrait (outlined in red) and the text region the pipeline assigned to it.

Each page also has a `page_image` (the whole page, faces numbered in red in reading order with their unit number).
Read the unit images; open the page image whenever a caption is cut off, the red outline is on the wrong person,
or the layout puts the names somewhere else on the page (a block of names keyed by position, "left to right").

## Rules
1. **Transcribe what is printed; never infer.** Copy names, nicknames, quotations and activities exactly as printed,
   keeping abbreviations ("Glee Club 2, 3, 4", "H. R. Sec.", "'27"). A wrong name is far worse than a missing one:
   if a name is not legible, give what you can read with `?` for unreadable letters and set `name_confidence: "low"`.
2. **Match the right text to the right face.** The text for a portrait is the text the yearbook's layout assigns to
   it: beside it (one-per-row), directly below it (grid / ovals), or in a name list keyed by position ("Top row,
   left to right: ..."). Use the numbers on the page image to count positions. If you cannot tell which text belongs
   to this face, set `match: "unsure"` and explain in `notes`; if the text clearly belongs to another face, set
   `match: "wrong_unit"` and give the correct name if you can.
3. One record per unit, in the order of `units`. Also add a record with `unit_id: null` for any senior portrait on
   these pages that has no unit (the detector missed it), with `face_number` from the page image or a position
   description in `notes`.
4. Units that are not a senior's individual portrait (a teacher, a group photo, a drawing, an ad, a face from a
   collage, an underclassman) get `person_kind` accordingly and only the name if printed.
5. Fields:
   - `name_as_printed`: the full name line verbatim (e.g. "MARY ELIZABETH O'CONNOR", "Smith, John W.").
   - `surname`, `given_names`: split from `name_as_printed`, keeping the printed spelling; title case is fine.
   - `nicknames`: every nickname printed in quotes or parentheses ("Betty", "Red").
   - `activities`: list of each club, team, office or honour as printed, with its years (e.g. "Football 3, 4").
   - `quote`: the motto, verse or characterising phrase, verbatim.
   - `plans`: stated future plans, college or occupation ("Will enter Purdue").
   - `course`: academic/commercial/general course, if printed. `homeroom`, `address`, `birth_date` if printed.
   - `other_text`: anything else printed for this person, verbatim.
   - `sex`: `F` or `M` only if the printed text makes it clear (Miss/Mr., a gendered first name you are sure of,
     "Girls' Glee Club", "his/her" in the write-up, a section headed "Boys"/"Girls"); else `unknown`. Put the basis
     in `sex_basis` ("name", "pronoun", "club", "section", "photo"). Never guess from the photograph alone;
     `photo` is allowed only together with another basis.
6. `legible`: yes / partly / no. `name_confidence`: high (every letter of the name clearly read) / low.

## Layout types (as the pipeline labels them; correct it in `layout_seen` if wrong)
- `row_bio`: one portrait per row, name and write-up beside it.
- `grid_below`: portraits in a grid, each name (and write-up) directly below its portrait.
- `grid_side`: grid of portraits with each name and write-up to one side.
- `name_block`: portraits without captions; names printed together in a block keyed by position.
- `ovals_below`: small ovals/vignettes with only a name below each.
- `page_single`: one senior per page.
- `other`.
