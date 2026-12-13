"""Shared helpers for the HathiTrust stage (ht_01..ht_03) of the city directory inventory.

Uses scripts/cdi_common.py (STATES etc.) when it exists; otherwise falls back to local constants.
"""
import csv
import os
import re
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)  # city_directory_inventory/
RAW = os.path.join(BASE, "raw")
INTERIM = os.path.join(BASE, "interim")

UA = ("city-directory-inventory/0.1 (academic research; contact via "
      "github.com/captgouda24/newspaper-scans)")

try:  # shared constants if the common module exists
    import sys
    sys.path.insert(0, HERE)
    from cdi_common import STATES  # noqa: F401
except Exception:  # pragma: no cover
    STATES = ["IL", "IN", "IA", "KS", "MI", "MN", "MO", "NE", "ND", "SD", "OH", "WI", "OK"]

YEAR_MIN, YEAR_MAX = 1880, 1930

# MARC 008 country codes (pub_place in the Hathifile) for the in-scope states.
MARC_STATE = {"ilu": "IL", "inu": "IN", "iau": "IA", "ksu": "KS", "miu": "MI", "mnu": "MN",
              "mou": "MO", "nbu": "NE", "ndu": "ND", "sdu": "SD", "ohu": "OH", "wiu": "WI",
              "oku": "OK", "dku": "SD"}  # dku = Dakota Territory (obsolete code)

# state names / abbreviations as they appear in LC headings, titles and imprints
STATE_NAMES = {
    "IL": ["Illinois", "Ill."], "IN": ["Indiana", "Ind."], "IA": ["Iowa", "Ia."],
    "KS": ["Kansas", "Kan.", "Kans."], "MI": ["Michigan", "Mich."], "MN": ["Minnesota", "Minn."],
    "MO": ["Missouri", "Mo."], "NE": ["Nebraska", "Neb.", "Nebr."],
    "ND": ["North Dakota", "N.D.", "N. D.", "N. Dak.", "N.Dak."],
    "SD": ["South Dakota", "S.D.", "S. D.", "S. Dak.", "S.Dak.", "Dakota", "Dakota Territory", "Dak."],
    "OH": ["Ohio", "O."], "WI": ["Wisconsin", "Wis.", "Wisc."],
    "OK": ["Oklahoma", "Okla.", "Indian Territory", "Ind. T.", "I.T.", "Okla. T.", "Oklahoma Territory"],
}
# all US state names (to recognise out-of-scope states in titles/subjects)
OTHER_STATES = {
    "AL": ["Alabama", "Ala."], "AZ": ["Arizona", "Ariz."], "AR": ["Arkansas", "Ark."],
    "CA": ["California", "Calif.", "Cal."], "CO": ["Colorado", "Colo."], "CT": ["Connecticut", "Conn."],
    "DE": ["Delaware", "Del."], "DC": ["District of Columbia", "D.C."], "FL": ["Florida", "Fla."],
    "GA": ["Georgia", "Ga."], "ID": ["Idaho"], "KY": ["Kentucky", "Ky."], "LA": ["Louisiana", "La."],
    "ME": ["Maine", "Me."], "MD": ["Maryland", "Md."], "MA": ["Massachusetts", "Mass."],
    "MS": ["Mississippi", "Miss."], "MT": ["Montana", "Mont."], "NV": ["Nevada", "Nev."],
    "NH": ["New Hampshire", "N.H."], "NJ": ["New Jersey", "N.J."], "NM": ["New Mexico", "N.M.", "N. Mex."],
    "NY": ["New York", "N.Y."], "NC": ["North Carolina", "N.C."], "OR": ["Oregon", "Or.", "Ore."],
    "PA": ["Pennsylvania", "Pa."], "RI": ["Rhode Island", "R.I."], "SC": ["South Carolina", "S.C."],
    "TN": ["Tennessee", "Tenn."], "TX": ["Texas", "Tex."], "UT": ["Utah"], "VT": ["Vermont", "Vt."],
    "VA": ["Virginia", "Va."], "WA": ["Washington", "Wash."], "WV": ["West Virginia", "W. Va.", "W.Va."],
    "WY": ["Wyoming", "Wyo."], "AK": ["Alaska"], "HI": ["Hawaii"],
}

# Fallback list of larger places (c. 1880-1930) used to recognise in-scope cities in titles when
# the record was not published in-state. Augmented at run time from interim/census_places.csv.
CITIES = {
    "IL": "Chicago|Peoria|Springfield|Rockford|Quincy|Joliet|East St. Louis|Bloomington|Aurora|Elgin|"
          "Decatur|Danville|Moline|Rock Island|Galesburg|Evanston|Cairo|Belleville|Champaign|Urbana|"
          "Jacksonville|Freeport|Ottawa|Streator|Kankakee|La Salle|Alton|Waukegan|Oak Park|Cicero|"
          "Lincoln|Mattoon|Kewanee|Dixon|Sterling|Pekin|Centralia|Canton|Galena|Beardstown|Macomb|"
          "Mount Vernon|Murphysboro|Harvey|Chicago Heights|Blue Island|Maywood|Highland Park|"
          "Granite City|Litchfield|Taylorville|Pana|Charleston|Paris|Marion|Herrin|Carbondale|"
          "Monmouth|Princeton|Peru|Belvidere|Woodstock|Lockport|Harrisburg|West Frankfort|Benton|"
          "Olney|Effingham|Vandalia|Hillsboro|Carlinville|Collinsville|Edwardsville|Rantoul|Wilmette",
    "IN": "Indianapolis|Evansville|Fort Wayne|Terre Haute|South Bend|Muncie|Anderson|Richmond|"
          "Lafayette|New Albany|Marion|Elkhart|Logansport|Kokomo|Michigan City|Hammond|East Chicago|"
          "Gary|Vincennes|Jeffersonville|Mishawaka|Huntington|Peru|Wabash|Frankfort|Crawfordsville|"
          "Bloomington|Columbus|Elwood|La Porte|Goshen|Madison|Washington|Brazil|Shelbyville|"
          "New Castle|Noblesville|Alexandria|Hartford City|Bedford|Seymour|Princeton|Valparaiso|"
          "Whiting|Clinton|Linton|Sullivan|Greencastle|Franklin|Martinsville|Connersville|Rushville|"
          "Decatur|Bluffton|Portland|Auburn|Kendallville|Plymouth|Warsaw|Tipton|Lebanon|Greenfield",
    "IA": "Des Moines|Davenport|Dubuque|Sioux City|Council Bluffs|Cedar Rapids|Burlington|"
          "Clinton|Keokuk|Ottumwa|Waterloo|Fort Dodge|Marshalltown|Muscatine|Mason City|Iowa City|"
          "Boone|Oskaloosa|Fort Madison|Creston|Cedar Falls|Newton|Centerville|Red Oak|Atlantic|"
          "Mount Pleasant|Le Mars|Charles City|Fairfield|Ames|Grinnell|Independence|Webster City|"
          "Shenandoah|Clarinda|Albia|Knoxville|Perry|Jefferson|Carroll|Denison|Washington|Decorah|"
          "Oelwein|Maquoketa|Spencer|Estherville|Algona|Storm Lake|Cherokee|Lyons|Anamosa|Vinton",
    "KS": "Kansas City|Topeka|Wichita|Leavenworth|Atchison|Lawrence|Fort Scott|Emporia|Hutchinson|"
          "Pittsburg|Parsons|Coffeyville|Independence|Salina|Newton|Arkansas City|Ottawa|Winfield|"
          "Chanute|Iola|Junction City|Manhattan|Abilene|Great Bend|Wellington|El Dorado|Dodge City|"
          "Girard|Paola|Olathe|Rosedale|Argentine|Holton|Clay Center|Concordia|Beloit|Hays|Garden City|"
          "McPherson|Lyons|Larned|Burlington|Cherryvale|Galena|Columbus|Oswego|Neodesha|Fredonia|"
          "Augusta|Eldorado|Marysville|Hiawatha|Horton|Osawatomie|Council Grove",
    "MI": "Detroit|Grand Rapids|Saginaw|Bay City|Kalamazoo|Jackson|Lansing|Battle Creek|Muskegon|"
          "Port Huron|Ann Arbor|Flint|Pontiac|Highland Park|Hamtramck|Manistee|Alpena|Ishpeming|"
          "Marquette|Menominee|Escanaba|Sault Ste. Marie|Calumet|Hancock|Houghton|Ironwood|Iron Mountain|"
          "Ludington|Traverse City|Cadillac|Big Rapids|Ypsilanti|Adrian|Monroe|Owosso|Niles|Benton Harbor|"
          "St. Joseph|Holland|Grand Haven|Coldwater|Hillsdale|Albion|Marshall|Sturgis|Three Rivers|"
          "Mount Clemens|Wyandotte|Dearborn|Royal Oak|Ionia|Alma|Mount Pleasant|Petoskey|Cheboygan|"
          "Negaunee|Wakefield|Bessemer|West Bay City|East Saginaw|Charlotte|Hastings|Greenville|Allegan|"
          "Dowagiac|Port Huron|Marine City|St. Johns",
    "MN": "Minneapolis|St. Paul|Duluth|Winona|Stillwater|Red Wing|Mankato|Faribault|St. Cloud|"
          "Rochester|Brainerd|Hibbing|Virginia|Eveleth|Austin|Albert Lea|Owatonna|Fergus Falls|"
          "Crookston|Moorhead|Little Falls|Hastings|New Ulm|Northfield|Willmar|Marshall|Worthington|"
          "Fairmont|Shakopee|Anoka|Chisholm|International Falls|Bemidji|Thief River Falls|South St. Paul|"
          "West Duluth|Two Harbors|Cloquet|Wabasha|Lake City|St. Peter|Waseca|Glencoe|Hutchinson",
    "MO": "St. Louis|Kansas City|St. Joseph|Springfield|Joplin|Sedalia|Hannibal|Jefferson City|"
          "Carthage|Moberly|Webb City|Cape Girardeau|Chillicothe|Sedalia|Independence|Columbia|"
          "Nevada|Brookfield|Mexico|Macon|Kirksville|Marshall|Boonville|Clinton|Lexington|Fulton|"
          "Louisiana|Poplar Bluff|Trenton|Warrensburg|Maryville|De Soto|Aurora|Carrollton|Rolla|"
          "Excelsior Springs|Flat River|Washington|St. Charles|Kennett|Sikeston|Neosho|Lamar|"
          "Butler|Richmond|Liberty|Glasgow|Ste. Genevieve|Webster Groves|Kirkwood|Maplewood|University City",
    "NE": "Omaha|Lincoln|South Omaha|Grand Island|Beatrice|Hastings|Kearney|Fremont|Nebraska City|"
          "Plattsmouth|Norfolk|Columbus|York|Falls City|Fairbury|McCook|North Platte|Seward|Crete|"
          "Tecumseh|Wahoo|Blair|Aurora|Holdrege|Alliance|Scottsbluff|Broken Bow|Chadron|Superior|"
          "Red Cloud|Wayne|Schuyler|David City|Central City|Hebron|Auburn|Sidney|Lexington",
    "ND": "Fargo|Grand Forks|Bismarck|Minot|Jamestown|Devils Lake|Valley City|Mandan|Dickinson|"
          "Wahpeton|Williston|Grafton|Lisbon|Mayville|Larimore|Hillsboro|Langdon|Bottineau|Rugby",
    "SD": "Sioux Falls|Aberdeen|Huron|Mitchell|Watertown|Lead|Deadwood|Rapid City|Yankton|Pierre|"
          "Brookings|Madison|Vermillion|Redfield|Hot Springs|Sturgis|Lennox|Canton|Milbank|Mobridge|"
          "Belle Fourche|Spearfish|Chamberlain|Flandreau|Webster|Britton|De Smet",
    "OH": "Cleveland|Cincinnati|Columbus|Toledo|Dayton|Akron|Youngstown|Canton|Springfield|"
          "Hamilton|Lima|Zanesville|Sandusky|Mansfield|Portsmouth|Newark|Lorain|Steubenville|"
          "East Liverpool|Marion|Findlay|Chillicothe|Lancaster|Ironton|Middletown|Piqua|Tiffin|"
          "Fremont|Norwalk|Elyria|Massillon|Alliance|Warren|Niles|Ashtabula|Painesville|Mount Vernon|"
          "Delaware|Marietta|Cambridge|Bellaire|Martins Ferry|Wooster|Xenia|Urbana|Sidney|Troy|"
          "Wapakoneta|Bucyrus|Galion|Kenton|Bellefontaine|Athens|Gallipolis|Pomeroy|Circleville|"
          "Washington Court House|Hillsboro|Wilmington|Lebanon|Norwood|Lakewood|East Cleveland|"
          "Barberton|Cuyahoga Falls|Kent|Ravenna|Salem|Wellsville|Coshocton|Dover|New Philadelphia|"
          "Uhrichsville|Dennison|Van Wert|Defiance|Napoleon|Bowling Green|Fostoria|Upper Sandusky|"
          "Ashland|Medina|Conneaut|Geneva|Shelby|Greenville|St. Marys|Celina|Nelsonville|Logan|"
          "Jackson|Wellston|Bridgeport|Lisbon|Columbiana|Hamilton|Covington|Ohio City",
    "WI": "Milwaukee|La Crosse|Oshkosh|Superior|Racine|Sheboygan|Green Bay|Eau Claire|Madison|"
          "Fond du Lac|Appleton|Kenosha|Wausau|Marinette|Janesville|Manitowoc|Ashland|Beloit|"
          "Stevens Point|Chippewa Falls|Watertown|Merrill|Neenah|Menasha|Waukesha|West Allis|"
          "Grand Rapids|Wisconsin Rapids|Rhinelander|Antigo|Marshfield|Baraboo|Portage|Two Rivers|"
          "Kaukauna|De Pere|Menomonie|Hudson|River Falls|Rice Lake|Monroe|Platteville|Whitewater|"
          "Beaver Dam|Fort Atkinson|Jefferson|Oconto|Hurley|Prairie du Chien|West Superior|Cudahy|"
          "Wauwatosa|Port Washington|Burlington|Lake Geneva|Ripon|Berlin|Waupun|Reedsburg|Sparta|Tomah",
    "OK": "Oklahoma City|Tulsa|Muskogee|Guthrie|Enid|Shawnee|Ardmore|Okmulgee|Bartlesville|"
          "McAlester|South McAlester|El Reno|Lawton|Chickasha|Ponca City|Sapulpa|Durant|Ada|Norman|"
          "Perry|Stillwater|Blackwell|Woodward|Altus|Hobart|Mangum|Anadarko|Pawhuska|Vinita|Tahlequah|"
          "Okemah|Holdenville|Wewoka|Seminole|Cushing|Drumright|Duncan|Pauls Valley|Purcell|Kingfisher",
}


def load_city_index(min_pop=0):
    """Return dict city_lower -> set(states). Uses census_places.csv if present."""
    idx = {}
    for st, s in CITIES.items():
        for c in s.split("|"):
            idx.setdefault(c.lower(), set()).add(st)
    cp = os.path.join(INTERIM, "census_places.csv")
    if os.path.exists(cp):
        with open(cp, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("state") not in STATES:
                    continue
                pops = [int(float(r.get(k) or 0)) for k in
                        ("pop_1880", "pop_1890", "pop_1900", "pop_1910", "pop_1920", "pop_1930")
                        if (r.get(k) or "").replace(".", "").isdigit()]
                if min_pop and (not pops or max(pops) < min_pop):
                    continue
                names = [r["place"]] + [v for v in (r.get("variants") or "").split("|") if v]
                for n in names:
                    n = n.strip()
                    if len(n) >= 4:
                        idx.setdefault(n.lower(), set()).add(r["state"])
    return idx


def norm_place(name):
    """Normalise a place name toward census spelling (Saint -> St.)."""
    name = re.sub(r"\s+", " ", (name or "")).strip(" .,:;")
    name = re.sub(r"\bSaint\b\.?", "St.", name)
    name = re.sub(r"\bSainte\b\.?", "Ste.", name)
    name = re.sub(r"\bSt\b\.?(?= )", "St.", name)
    name = re.sub(r"^Ft\.? ", "Fort ", name)
    name = re.sub(r"^Mt\.? ", "Mount ", name)
    return name


def slug(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "unk"


def publisher_slug(pub):
    """First word of the normalised publisher ('R.L. Polk & Co.' -> 'polk')."""
    p = (pub or "").lower()
    p = re.sub(r"\[|\]|\bpub(lished|lishers|lishing)?\b.*?\bby\b", " ", p)
    p = re.sub(r"\b([a-z]\.\s*)+", " ", p)  # drop initials like 'r.l.'
    p = re.sub(r"^\s*(the|printed|press of|compiled|publ\w*|by)\b", " ", p)
    words = re.findall(r"[a-z][a-z'-]+", p)
    stop = {"the", "by", "of", "and", "co", "company", "publishers", "publisher", "pub", "press",
            "printed", "printing", "for", "compiled", "compilers", "s", "n", "sn"}
    for w in words:
        w = w.strip("'")
        if w.endswith("'s"):
            w = w[:-2]
        if w and w not in stop and len(w) > 1:
            return slug(w)
    return "unk"
