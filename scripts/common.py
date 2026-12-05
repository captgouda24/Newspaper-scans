import numpy as np, pandas as pd

def haversine_mi(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 3958.8 * 2 * np.arcsin(np.sqrt(a))

def load_titles():
    d = pd.read_csv("data/raw/ca_titles.csv", dtype={"lccn": str}).drop_duplicates("lccn")
    d["english"] = d.language.fillna("").str.contains("English")
    d["fy"] = pd.to_datetime(d.first_issue, errors="coerce").dt.year
    d["ly"] = pd.to_datetime(d.last_issue, errors="coerce").dt.year
    return d

def load_cities():
    c = pd.read_csv("data/ref/cities_1910.csv")
    c = c[(c.pop1910_k >= 25) & (c.pop1910_k <= 250)].reset_index(drop=True)
    c["center"] = c.city + ", " + c.state
    return c

def own_city(titles, city_row):
    """Titles published in the center city: city-name match in same state, or within 5 miles."""
    nm = city_row.city.lower().replace("st. ", "saint ").replace(".", "")
    cities = titles.city.fillna("").str.lower().str.replace(".", "", regex=False).str.replace("st ", "saint ", regex=False)
    match = cities.apply(lambda s: nm in [x.strip() for x in s.split(";")]) & (titles.state == city_row.state)
    dist = haversine_mi(city_row.lat, city_row.lon, titles.lat.values, titles.lon.values)
    return match.values | (dist < 5)
