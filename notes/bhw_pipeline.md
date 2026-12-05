# Bäcker-Peral & Wittenbrink, "Cataloging Growth: A Re-Evaluation of 1900–1990" (Oct 2026)
Source: https://veronicabp.github.io/website/VBP_BHW_CostOfLiving.pdf (summary from a full read; page numbers are the printed ones)

- No layout step. Whole catalog pages go to Gemini 3 Pro (p.7, p.39). The prompt is on pp.39–42 and asks for JSON only.
- Schema: products[] {name, description, short_description, hs_code, is_accessory, brand_name, versions[] {name, price, installments_price, downpayment_price, monthly_price, attributes{}, product_code}} (p.40).
- Required attributes: shipping_weight, warranty_length, material, origin_country, num_units, includes_accessories (p.41).
- Categories assigned by GPT-5-mini (UNSPSC). Embeddings from text-embedding-3-small (p.7, p.12).
- Validation: only "We manually audited hundreds of pages and found low error rates" (p.42). No field-level accuracy figures.
- Cost: ~3,000 input and 9,000 output tokens per page, about $0.06/page (p.39).
- Product matching: hedonic ridge regression per category; nearest substitute by embedding similarity; an exact match needs same UNSPSC, weight and brand, mutual nearest neighbours and cosine > 0.8 (p.17). Only 16% of products are matched year to year.
- What carries over to us: page- or crop-level VLM extraction with a fixed JSON schema. We need our own validation (they give none) and our own segmentation (we take boxes from American Stories).
