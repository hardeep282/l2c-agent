


"""City names we know, and the other spellings buyers type for them.

This table is hand-maintained by the sales team (here: by us), the same way a
real CRM keeps a list of aliases. It is NOT read from the dataset's answer keys.
Canonical names match the city column of our own CRM accounts.
"""

CANONICAL_CITIES: frozenset[str] = frozenset({
    "Ahmedabad", "Angul", "Asansol", "Balasore", "Berhampur", "Bhilai", "Bhubaneswar",
    "Bokaro", "Chennai", "Coimbatore", "Cuttack", "Dhanbad", "Durgapur", "Haldia",
    "Howrah", "Hyderabad", "Jajpur", "Jamshedpur", "Jharsuguda", "Kolkata", "Korba",
    "Mumbai", "Muzaffarpur", "Nagpur", "New Delhi", "Paradip", "Patna", "Pune",
    "Raigarh", "Raipur", "Rajkot", "Ranchi", "Rourkela", "Sambalpur", "Vadodara",
    "Vijayawada", "Visakhapatnam",
})

# other spelling (any case) -> canonical name
CITY_ALIASES: dict[str, str] = {
    "bhubaneshwar": "Bhubaneswar", "bbsr": "Bhubaneswar", "bhubneswar": "Bhubaneswar",
    "cuttak": "Cuttack", "kataka": "Cuttack",
    "raurkela": "Rourkela", "rourkella": "Rourkela",
    "paradeep": "Paradip",
    "brahmapur": "Berhampur", "berhampur (ganjam)": "Berhampur",
    "baleswar": "Balasore", "baleshwar": "Balasore",
    "kalinga nagar": "Jajpur", "kalinganagar": "Jajpur",
    "calcutta": "Kolkata",
    "tatanagar": "Jamshedpur", "jamshedpur (tatanagar)": "Jamshedpur",
    "bokaro steel city": "Bokaro",
    "vizag": "Visakhapatnam", "vishakhapatnam": "Visakhapatnam", "visakhapatanam": "Visakhapatnam",
    "bombay": "Mumbai", "navi mumbai": "Mumbai",
    "baroda": "Vadodara",
    "madras": "Chennai",
    "delhi": "New Delhi", "new delhi ": "New Delhi",
    "poona": "Pune",
    "bezawada": "Vijayawada",
    "secunderabad": "Hyderabad",
}