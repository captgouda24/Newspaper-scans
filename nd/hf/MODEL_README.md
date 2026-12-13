---
license: other
license_name: mit-and-apache-2.0
language:
- en
pipeline_tag: image-text-to-text
base_model:
- zai-org/GLM-OCR
- ATH-MaaS/OvisOCR3
tags:
- ocr
- historical-documents
- business-directories
---

# Dun reference book readers

Two small vision-language models fine-tuned to read the firm listings of *The Mercantile Agency Reference Book*
(R. G. Dun & Co., 1900s to 1920s) from scans, writing one line of text per printed entry. They are meant to be used
**together**: each reads every crop, and the two readings are merged. Their mistakes fall on different lines, which
is what makes the pair better than either one.

| Folder | Fine-tuned from | Size | Licence of the base model |
|---|---|---|---|
| `dun-glm/` | [GLM-OCR](https://huggingface.co/zai-org/GLM-OCR) (`zai-org/GLM-OCR`, 0.9B parameters) | 2.2 GB | MIT |
| `dun-ovis/` | [OvisOCR3](https://huggingface.co/ATH-MaaS/OvisOCR3) (`ATH-MaaS/OvisOCR3`, 0.8B parameters, itself built on `Qwen/Qwen3.5-0.8B`) | 1.7 GB | Apache-2.0 |
| `gguf/` | the same two readers for llama.cpp (`.gguf` and `.mmproj.gguf` each) | 2.1 GB | as above |

This is version 3 of both readers (`ft_glm_dun_v3`, `ft_ovis_dun_v3`). Data read with them:
[captgouda24/r-g-dun](https://huggingface.co/datasets/captgouda24/r-g-dun) (January 1913 and January 1920).

## What they read and what they write

Input: one crop of a page, a third of one of its five columns (about 700 by 1,700 pixels at the scan's full
resolution), with the prompt `Text Recognition:`. Output: one line per printed entry, fields separated by `|`.

```
T|CUMBERLAND|Cass|5 D|637|A Banking Town|        a town heading: name, county, map grid, population, banking note, other note
T|?|||||cont                                      the crop starts (or a band starts) inside a town whose heading is not in view
F|T|Johnson Albert|Gro & Del|H|3½|                a firm: margin symbol, name, line of trade, capital code, credit code, note
```

The rating codes are the book's own: capital `AA, A+, A, B+, B, C+, C, D+, D, E, F, G, H, J, K, L, M` and credit
`A1, 1, 1½, 2, 2½, 3, 3½, 4`; either can be absent. Margin symbols are written with one agreed character per mark.

The readers do not decide which town a firm belongs to beyond the headings they see, and they do not see the page's
running head. Towns, cities and states are worked out afterwards by rules (see "The rest of the pipeline").

## How they were trained

Both readers were trained the same way, with the project's `ft_train.py`: a **full fine-tune** (no adapters) from the
released weights, batch size 1 with gradient accumulation, bf16, on pairs of (crop image, the lines above).

1. **Version 1.** 1,294 crops holding 63,383 firm lines, from 25 tasks of the January 1905 and January 1910 editions
   that collaborators had transcribed with Claude (Opus) under the project's task guide. Three epochs, about two
   hours per reader on one GPU. Two tasks were held out and never trained on.
2. **Version 2.** Measured on January 1920, version 1 got about 2% of rating codes wrong and read one-line entries
   of very small places as firms. Eight 1920 tasks were labelled by Claude Opus (one worker per scan image); six were
   added to the training and two held out. Three more epochs from the version 1 weights at learning rate 1e-5,
   15 minutes on a rented RTX 4090. January 1913 was measured too and needed no training.
3. **Version 3.** 1920 prints margin marks the first labels had no character for, and each labeller had chosen its
   own stand-in. One character per mark was fixed, the margin marks of the 1920 sample were read again, and both
   readers were retrained from version 1 on the corrected labels.

One pair of readers serves all editions; nothing is edition-specific.

## Accuracy

Share of rows where firm name, capital code and credit code all equal the reference transcription, on tasks never
trained on, both readers merged (10 December 2026):

| Held-out task | Version 3 |
|---|---|
| January 1920, two tasks | 98.2% and 98.6% (margin symbols 99.3% and 99.5%) |
| January 1913, two tasks | 99.0% and 98.1% |
| January 1910, one task | 98.0% |
| January 1905, one task | 98.9% |

The reference rows are Claude's or collaborators' transcriptions, which are not error-free themselves. A later check
of the whole pipeline's output against the scans (657 rows, 12 December 2026) found the capital code wrong on 0.3%
of rows, the credit code on 0.5%, the trade on 0.9% and the firm name on 1.6%.

## Known behaviour to plan for

- **Invented town headings.** A full-width city heading is cut into five slices by the column crops. Shown a slice
  ("ISCO, SAN FRANC"), the Ovis reader tends to write a complete town line with a made-up name, county, grid and
  population (`T|SILICON VALLEY|San Francisco|4 H|238910||`). The cause is in the training labels, which give a full
  town line for such slices. The pipeline's rules catch these; a reader used alone will not.
- **Loops.** The GLM reader occasionally repeats a line or a field until its token limit, mostly on pages that are
  not firm listings (maps, tables).
- **Pages that are not firm listings** (bank directories, state maps, collection laws) mostly give no firm lines, but
  a few stray lines are written as firms.
- **State lines.** `S|` lines written by the readers are not reliable and should be ignored; the state is on the
  page's running head.
- The readers were trained on 1905, 1910 and 1920 and measured on 1913. Other editions should be measured before use,
  and fine-tuned on a few labelled tasks if they fall short (98% of full rows and 99% of rating codes is the level
  of the editions above).

## Serving them

With vLLM, one server per reader plus the released GLM-OCR for running heads and city headings. A 16 GB card holds
all three.

```bash
vllm serve ./dun-glm   --served-model-name dun    --port 8104 --max-model-len 8192 --limit-mm-per-prompt '{"video": 0}'
vllm serve ./dun-ovis  --served-model-name dunb   --port 8105 --max-model-len 8192 --limit-mm-per-prompt '{"video": 0}'
vllm serve zai-org/GLM-OCR --served-model-name glm-ocr --port 8101 --max-model-len 4096 --limit-mm-per-prompt '{"video": 0}'
```

Each server needs `--gpu-memory-utilization` set to its own share of the card. With llama.cpp, use the files in
`gguf/` (`-m <reader>.gguf --mmproj <reader>.mmproj.gguf`).

## The rest of the pipeline

The readers are one step. The project's pipeline cuts the crops from the Library of Congress scans, sends every crop
to both readers, merges the readings, reads each page's running head, names the town, city and state of every firm,
and builds the rows. One command runs a range of scan images end to end:

```bash
python scripts/smallmodel/dun_run.py --loc-id jan1920v207p1 --edition 1920-01 --first 231 --last 234 --per-task 2 \
    --out out/test --model dun --url http://127.0.0.1:8104/v1 --second-model dunb --second-url http://127.0.0.1:8105/v1 \
    --ocr-model glm-ocr --ocr-url http://127.0.0.1:8101/v1 --pieces 2
```

The pipeline, the training script (`ft_train.py`), the tools for bringing in a new edition (sampling tasks, labelling
briefs, scoring, building training data) and the step-by-step recipe are in the project's GitHub repository.

## Licence

Each reader keeps the licence of the model it was fine-tuned from (checked on the base models' pages, 12 December 2026).

- `dun-glm/` and `gguf/ft_glm_dun_v3*`: a fine-tune of [GLM-OCR](https://huggingface.co/zai-org/GLM-OCR), which is released
  under the **MIT** licence. All weights were changed by the fine-tuning described above.
- `dun-ovis/` and `gguf/ft_ovis_dun_v3*`: a fine-tune of [OvisOCR3](https://huggingface.co/ATH-MaaS/OvisOCR3), which is
  released under the **Apache License 2.0** (copy in `dun-ovis/LICENSE`). All weights were changed by the fine-tuning
  described above; the tokenizer and processor files are OvisOCR3's.

The scans the readers were trained on are from the Library of Congress's Dun & Bradstreet Reference Book collection,
whose contents the Library states are in the public domain and free to use and reuse.
