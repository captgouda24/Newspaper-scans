"""Place constants for the Internet Archive stage of the city directory inventory.

STATES mirrors the shared constant in cdi_common.py (imported when available).
MAJOR_CITIES: roughly the largest ~150-170 cities (1900-1930 censuses) in the 13 in-scope states, used to
build IA title queries and as a fallback place gazetteer when interim/census_places.csv is not present.
"""

try:  # shared constant, if the common module exists
    from cdi_common import STATES  # type: ignore
except Exception:  # pragma: no cover
    STATES = ["IL", "IN", "IA", "KS", "MI", "MN", "MO", "NE", "ND", "SD", "OH", "WI", "OK"]

STATE_NAMES = {
    "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "MI": "Michigan",
    "MN": "Minnesota", "MO": "Missouri", "NE": "Nebraska", "ND": "North Dakota",
    "SD": "South Dakota", "OH": "Ohio", "WI": "Wisconsin", "OK": "Oklahoma",
}

# Abbreviations as they appear in 19th/20th century titles and catalog subjects.
STATE_ABBREVS = {
    "IL": ["Ill.", "Ill", "Ills."], "IN": ["Ind.", "Ind"], "IA": ["Iowa", "Ia."],
    "KS": ["Kan.", "Kans.", "Kas."], "MI": ["Mich.", "Mich"], "MN": ["Minn.", "Minn"],
    "MO": ["Mo."], "NE": ["Neb.", "Nebr."], "ND": ["N.D.", "N. D.", "N. Dak.", "No. Dak."],
    "SD": ["S.D.", "S. D.", "S. Dak.", "So. Dak."], "OH": ["Ohio", "O."],
    "WI": ["Wis.", "Wisc."], "OK": ["Okla.", "Ok.", "Ind. T.", "Indian Territory", "Okla. Ter."],
}

# All US states (for detecting directories of other states).
ALL_STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}

MAJOR_CITIES = {
    "IL": ["Chicago", "Peoria", "Rockford", "Springfield", "East St. Louis", "Joliet", "Quincy",
           "Aurora", "Decatur", "Elgin", "Bloomington", "Danville", "Rock Island", "Moline",
           "Evanston", "Galesburg", "Belleville", "Cicero", "Oak Park", "Champaign", "Urbana",
           "Freeport", "Kankakee", "Jacksonville", "Alton", "Streator", "Waukegan", "Ottawa",
           "La Salle", "Mattoon", "Cairo", "Dixon", "Sterling", "Lincoln", "Granite City"],
    "IN": ["Indianapolis", "Evansville", "Fort Wayne", "Terre Haute", "South Bend", "Gary",
           "Hammond", "Muncie", "Anderson", "Richmond", "East Chicago", "Lafayette", "Kokomo",
           "Marion", "Elkhart", "Logansport", "New Albany", "Michigan City", "Mishawaka",
           "Bloomington", "Vincennes", "Huntington", "Crawfordsville", "La Porte", "Peru",
           "Jeffersonville", "Frankfort", "Goshen", "Elwood", "Wabash"],
    "IA": ["Des Moines", "Sioux City", "Davenport", "Cedar Rapids", "Waterloo", "Dubuque",
           "Council Bluffs", "Burlington", "Clinton", "Ottumwa", "Mason City", "Fort Dodge",
           "Keokuk", "Muscatine", "Marshalltown", "Iowa City", "Boone", "Ames", "Newton",
           "Fort Madison", "Oskaloosa", "Creston", "Charles City", "Cedar Falls"],
    "KS": ["Kansas City", "Wichita", "Topeka", "Hutchinson", "Leavenworth", "Atchison",
           "Coffeyville", "Pittsburg", "Lawrence", "Salina", "Fort Scott", "Emporia",
           "Parsons", "Independence", "Arkansas City", "Chanute", "Winfield", "Newton",
           "Junction City", "Manhattan", "Ottawa"],
    "MI": ["Detroit", "Grand Rapids", "Flint", "Saginaw", "Lansing", "Kalamazoo", "Bay City",
           "Jackson", "Battle Creek", "Pontiac", "Hamtramck", "Highland Park", "Muskegon",
           "Port Huron", "Ann Arbor", "Pontiac", "Marquette", "Sault Ste. Marie", "Escanaba",
           "Menominee", "Ironwood", "Calumet", "Hancock", "Alpena", "Traverse City",
           "Manistee", "Ludington", "Adrian", "Monroe", "Ypsilanti", "Benton Harbor",
           "Owosso", "Cadillac"],
    "MN": ["Minneapolis", "St. Paul", "Duluth", "Winona", "Rochester", "St. Cloud", "Mankato",
           "Stillwater", "Hibbing", "Virginia", "Faribault", "Red Wing", "Albert Lea",
           "Austin", "Brainerd", "Fergus Falls", "Owatonna", "Crookston", "New Ulm"],
    "MO": ["St. Louis", "Kansas City", "St. Joseph", "Springfield", "Joplin", "Sedalia",
           "Hannibal", "Jefferson City", "Webb City", "Carthage", "Moberly", "Cape Girardeau",
           "Sedalia", "Columbia", "Chillicothe", "Poplar Bluff", "Independence", "Nevada",
           "Kirksville", "Maryville", "Mexico", "Fulton", "Marshall", "Clinton", "Boonville"],
    "NE": ["Omaha", "Lincoln", "South Omaha", "Grand Island", "Hastings", "Beatrice",
           "Kearney", "Fremont", "Norfolk", "Nebraska City", "North Platte", "Columbus",
           "York", "Falls City", "Plattsmouth", "Scottsbluff"],
    "ND": ["Fargo", "Grand Forks", "Minot", "Bismarck", "Jamestown", "Mandan", "Devils Lake",
           "Valley City", "Dickinson", "Williston", "Wahpeton"],
    "SD": ["Sioux Falls", "Aberdeen", "Lead", "Deadwood", "Rapid City", "Mitchell", "Watertown",
           "Huron", "Yankton", "Pierre", "Brookings", "Vermillion", "Madison"],
    "OH": ["Cleveland", "Cincinnati", "Columbus", "Toledo", "Akron", "Dayton", "Youngstown",
           "Canton", "Springfield", "Lakewood", "Hamilton", "Lorain", "Zanesville", "Lima",
           "East Cleveland", "Newark", "Mansfield", "Portsmouth", "Marion", "Steubenville",
           "East Liverpool", "Sandusky", "Norwood", "Middletown", "Warren", "Chillicothe",
           "Findlay", "Massillon", "Elyria", "Barberton", "Tiffin", "Piqua", "Ironton",
           "Bellaire", "Cambridge", "Fremont", "Alliance", "Marietta", "Mount Vernon",
           "Lancaster", "Xenia", "Ashtabula", "Fostoria", "Wooster", "Delaware", "Sidney"],
    "WI": ["Milwaukee", "Racine", "Superior", "Madison", "Oshkosh", "La Crosse", "Sheboygan",
           "Kenosha", "Green Bay", "Fond du Lac", "Eau Claire", "Appleton", "Wausau",
           "Manitowoc", "Janesville", "Marinette", "Beloit", "West Allis", "Ashland",
           "Stevens Point", "Chippewa Falls", "Watertown", "Neenah", "Menasha", "Waukesha",
           "Merrill", "Marshfield"],
    "OK": ["Oklahoma City", "Tulsa", "Muskogee", "Enid", "Okmulgee", "Shawnee", "Ardmore",
           "Guthrie", "Bartlesville", "Lawton", "McAlester", "Ponca City", "Sapulpa",
           "Chickasha", "El Reno", "Norman", "Durant", "Ada", "Blackwell", "Perry"],
}


def city_state_pairs():
    seen = set()
    for st, cities in MAJOR_CITIES.items():
        for c in cities:
            if (st, c) not in seen:
                seen.add((st, c))
                yield st, c
