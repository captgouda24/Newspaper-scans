# American Stories: what is actually released (checked 2026-12-05)

- Paper: https://arxiv.org/abs/2308.12477. Table 1 reports 221M ad boxes. Section 3 says coordinates for all content regions are provided.
- HF dataset https://huggingface.co/datasets/dell-research-harvard/AmericanStories (faro_{year}.tar.gz, about 6–7.6 GB/year for 1900–1922; 1.4–2.1 GB for 1923–25).
  - Byte-range samples from 1910 and 1923 (main) and 1910 (v0.1.0), about 4,600 pages, contain only `article`, `headline` and `author` boxes.
  - There are **no ad boxes**. The box ids have gaps, which suggests the other classes were filtered out after detection (our inference).
  - Each record has lccn, edition date, the jp2 scan URL, box coordinates in full-scan pixels and raw_text.
- The GitHub label map (src/label_maps/label_map_layout.json) has 10 classes, including `cartoon_or_advertisement`.
- The layout weights are public (layout_model_new.onnx, YOLOv8m) in the Dropbox linked from https://github.com/dell-research-harvard/AmericanStories.
- Plan: run their layout ONNX ourselves on the pilot pages to get ad boxes. We can still reuse their released article boxes to find market-report text.
- biglam/AmericanStories-parquet has article-level rows only, with no boxes.
