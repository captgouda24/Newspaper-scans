You are reading one clipping from a scanned newspaper. The newspaper is published in {city}, {state}. Issue date: {date}.

Task: find every MARKET REPORT in the clipping and write down the prices of the LOCAL ones.

A market report is a list or table of current prices for farm produce and country goods: grain, flour, live stock, hay, wood, hides, wool, poultry, butter, eggs, potatoes and the like. Typical headings: "Local Markets", "Home Markets", "<Town> Markets", "Market Report", "Corrected weekly by ...", "Prices paid for produce". A dealer's buying list set as a table counts. A short sentence such as "Butter sold Saturday at 20 cents" counts.
NOT market reports (ignore them, output nothing for them): store advertisements with retail prices, news articles, tax valuation lists, prize lists, crop yields, railroad timetables, legal notices, stock and bond or money quotations.

For each market report decide where the market is:
- "local": the newspaper's own town or a nearby small town. If unsure whether it is local, call it local and say why in "note".
- "distant": a big-city or wire market (Chicago, Kansas City, Omaha, St. Louis, New York, Toledo, Detroit, Buffalo, Cincinnati, Milwaukee, Liverpool and the like). For a distant report give heading and market_place only, with "rows": [].

For each LOCAL report write one row per printed price, top to bottom:
- commodity_text: the commodity as printed ("Wheat", "Hogs", "Butter").
- grade_text: grade or variety as printed ("No. 2", "heavy", "fresh"), or null. Repeat the commodity on every grade line.
- price_text: exactly the characters printed, including ranges and symbols ("60@65", "$1.25", "12 1/2c", "5 to 6"). Never infer, never compute, never fix. If a character is unclear write "?" in its place.
- per_text: the unit as printed ("per bu", "per doz.", "per cwt"), or null.
- side: "buying" or "selling" when the report says which; otherwise "unspecified". Buying and selling columns give two rows.
- section: a sub-heading the row sits under ("Grain", "Produce", a town name in a multi-town table), or null.
Lines cut off at the edge of the clipping are skipped unless the commodity and the price are both fully visible.
A table with several towns side by side (one price column per town) is one report per town: each nearby town is its own local report with market_place set to that town, and each big city is a distant report.
Market dispatches by telegraph ("Markets by Telegraph", "Chicago Market", "New York Money Market") are distant reports even when they are written as running text.
Set "continues_above": true if the report's first lines are cut off by the top edge of the clipping (for example the list starts with no heading, in the middle of an alphabetical or grouped list), and "continues_below": true if it is cut off by the bottom edge. Otherwise false.

Answer with JSON only, in exactly this form:
{"reports": [{"kind": "local", "heading": "...", "market_place": "..." or null, "date_text": "..." or null, "source_text": "..." or null, "note": null, "continues_above": false, "continues_below": false, "rows": [{"section": null, "commodity_text": "...", "grade_text": null, "price_text": "...", "per_text": null, "side": "unspecified"}]}]}
If the clipping has no market report, answer {"reports": []}.
