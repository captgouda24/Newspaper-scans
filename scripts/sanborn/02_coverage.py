"""Coverage tables from the LoC Labs Sanborn data package (data/sanborn/loc_labs_metadata.csv.gz).
Outputs (output/sanborn/coverage/):
  national_by_period.csv   editions/sheets held vs digitized, by publication period
  state_1900_1925.csv      per state: towns, editions, sheets held and digitized, 1900-1925
  index_<state>_1900_1925.csv  edition-level index (town, county, date, sheets, digitized, item, IIIF manifest, lat/lon)
Sheets = the catalog's "N sheet(s)" note (sheets in the atlas). Files = image files online (Number_of_files)."""
import pandas as pd, re, os
d = pd.read_csv("data/sanborn/loc_labs_metadata.csv.gz", low_memory=False)
d["sheets"] = d.Notes.fillna("").str.extract(r"(\d+)\s*sheet", flags=re.I)[0].astype(float)
d["date"] = d.Date.astype(str)
d["year"] = pd.to_numeric(d.date.str[:4], errors="coerce")
# atlases with paste-in corrections carry a date range, e.g. "1925-05 - 1948-09"
d["paste_in_range"] = d.date.str.contains(r"\d{4}.*\s-\s.*\d{4}|\d{4}-\d{2}-\d{4}", regex=True)
d["dig"] = d.Digitized.astype(bool)
d["files_online"] = d.Number_of_files.where(d.dig, 0)
d["item_id"] = d.Id.str.rstrip("/").str.split("/").str[-1]
os.makedirs("output/sanborn/coverage", exist_ok=True)
bins = [1860, 1900, 1926, 1931, 1964, 2100]
labs = ["1867-1899", "1900-1925", "1926-1930", "1931-1963", "1964+"]
d["period"] = pd.cut(d.year, bins=bins, labels=labs, right=False)
g = d.groupby("period", observed=False).agg(editions=("Id", "size"), editions_digitized=("dig", "sum"),
    sheets=("sheets", "sum"), sheets_in_digitized=("sheets", lambda s: s[d.loc[s.index, "dig"]].sum()),
    files_online=("files_online", "sum"), towns=("Location_full_name", "nunique"))
g.loc["all"] = [len(d), d.dig.sum(), d.sheets.sum(), d.sheets[d.dig].sum(), d.files_online.sum(), d.Location_full_name.nunique()]
g["share_editions_digitized"] = (g.editions_digitized / g.editions).round(3)
g.to_csv("output/sanborn/coverage/national_by_period.csv"); print(g)
p = d[(d.year >= 1900) & (d.year <= 1925) & (d.Country_text == "United States")]
s = p.groupby("State_text").agg(towns=("Location_full_name", "nunique"), editions=("Id", "size"),
    editions_digitized=("dig", "sum"), sheets=("sheets", "sum"),
    sheets_digitized=("sheets", lambda x: x[p.loc[x.index, "dig"]].sum()),
    towns_with_2plus_digitized=("Location_full_name", lambda x: (p.loc[x.index][p.loc[x.index, "dig"]].groupby("Location_full_name").size() >= 2).sum()))
s.sort_values("sheets_digitized", ascending=False).to_csv("output/sanborn/coverage/state_1900_1925.csv")
print(s.sum())
cols = ["State_text", "City_text", "County_text", "date", "year", "sheets", "Number_of_files", "dig", "paste_in_range",
        "item_id", "IIIF_manifest", "Latitude", "Longitude", "Location_secondary_text"]
for st in ["Iowa", "Pennsylvania"]:
    x = p[p.State_text == st][cols].sort_values(["City_text", "date"])
    x.to_csv(f"output/sanborn/coverage/index_{st.lower()}_1900_1925.csv", index=False)
    print(st, len(x), "editions;", x.dig.sum(), "digitized;", x.sheets.sum(), "sheets;", x.City_text.nunique(), "towns")
