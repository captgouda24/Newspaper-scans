import json, math
S = "/tmp/claude-0/s/436876487249/scratchpad/ksmap"
T = json.load(open(S + "/dl/counties-10m.json"))
sx, sy = T["transform"]["scale"]; tx, ty = T["transform"]["translate"]
arcs = []
for a in T["arcs"]:
    x = y = 0; pts = []
    for dx, dy in a:
        x += dx; y += dy; pts.append((x * sx + tx, y * sy + ty))
    arcs.append(pts)
def arc(i):
    return arcs[i] if i >= 0 else arcs[~i][::-1]
def ring(ix):
    pts = []
    for i in ix:
        p = arc(i); pts += p if not pts else p[1:]
    return pts
LON0, LAT0 = -98.4, 38.5
K = math.cos(math.radians(LAT0))
W = 1000
# Kansas bbox approx lon -102.05..-94.59, lat 36.99..40.0
X0, X1, Y0, Y1 = -102.06, -94.58, 36.99, 40.01
scale = W / ((X1 - X0) * K)
H = round((Y1 - Y0) * scale)
def proj(lon, lat):
    return ((lon - X0) * K * scale, (Y1 - lat) * scale)
out = []
for g in T["objects"]["counties"]["geometries"]:
    if not str(g["id"]).startswith("20"):
        continue
    polys = g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]
    d = ""
    for poly in polys:
        for r in poly:
            pts = [proj(*p) for p in ring(r)]
            d += "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + "Z"
    out.append({"id": g["id"], "n": g["properties"]["name"], "d": d})
st = [g for g in T["objects"]["states"]["geometries"] if g["id"] == "20"][0]
sd = "".join("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in (proj(*p) for p in ring(r))) + "Z" for poly in ([st["arcs"]] if st["type"] == "Polygon" else st["arcs"]) for r in poly)
json.dump({"w": W, "h": H, "x0": X0, "y1": Y1, "k": K * scale, "s": scale, "counties": out, "state": sd}, open(S + "/data/geo.json", "w"))
print(len(out), H, len(json.dumps(out)))
