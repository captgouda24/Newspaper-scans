"""Clip Atack's US railroad GIS (1826-1911, field InOpBy = first year in operation) to a region.
Usage: python scripts/maps/02_atack_region.py <lat> <lon> <radius mi> <tag>
Source: https://my.vanderbilt.edu/jeremyatack/data-downloads/ (RR1826-1911Modified103123.zip)."""
import sys, zipfile, tempfile, geopandas as gpd
from shapely.geometry import Point
lat, lon, rad, tag = float(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
tmp = tempfile.mkdtemp(); zipfile.ZipFile("data/raw/maps/atack/RR1826-1911Modified103123.zip").extractall(tmp)
g = gpd.read_file(f"{tmp}/RR1826-1911Modified103123.shp")
c = gpd.GeoSeries([Point(lon, lat)], crs=4326).to_crs(g.crs).iloc[0]
g = g[g.intersects(c.buffer(rad * 1609.34))]
g.to_crs(4326).to_file(f"data/maps/atack_rr_{tag}.gpkg", driver="GPKG")
print(len(g), "segments;", g.groupby("InOpBy").Miles.sum().cumsum().iloc[-1].round(0), "miles by 1911")
