"""
Dictionary of tuples. Each location name maps to a (lat,lon) tuple.

"""
NODES = {
    "UET Lahore": (31.5799, 74.3563),
    "Allama Iqbal International Airport": (31.5216, 74.4036),
    "Badshahi Mosque": (31.5881, 74.3109),
    "Lahore Fort": (31.5880, 74.3155),
    "Minar-e-Pakistan": (31.5925, 74.3095),
    "Lahore Junction Railway Station": (31.5761, 74.3347),
    "Data Darbar": (31.5767, 74.3046),
    "Anarkali Bazaar": (31.5656, 74.3141),
    "Liberty Market": (31.5102, 74.3441),
    "MM Alam Road": (31.5124, 74.3514),
    "Packages Mall": (31.4715, 74.3547),
    "Emporium Mall": (31.4673, 74.2660),
    "Gaddafi Stadium": (31.5136, 74.3333),
    "Punjab University (New Campus)": (31.4981, 74.3065),
    "Jilani Park (Race Course)": (31.5432, 74.3346),
    "Lahore Zoo": (31.5561, 74.3259),
    "DHA Phase 5 (Penta Square)": (31.4616, 74.4084),
    "Bahria Town (Grand Jamia Mosque)": (31.3681, 74.1846),
    "Dolmen Mall Lahore": (31.4665, 74.4358),
    "Kalma Chowk": (31.5036, 74.3315)
}

# Pairs of connected Lahore landmarks (undirected road network)
EDGES = [
    # North / Old Lahore / UET corridor
    ("UET Lahore", "Lahore Junction Railway Station"),
    ("UET Lahore", "Allama Iqbal International Airport"),
    ("Lahore Junction Railway Station", "Badshahi Mosque"),
    ("Lahore Junction Railway Station", "Lahore Fort"),
    ("Lahore Junction Railway Station", "Anarkali Bazaar"),
    ("Lahore Junction Railway Station", "Lahore Zoo"),
    ("Badshahi Mosque", "Lahore Fort"),
    ("Badshahi Mosque", "Minar-e-Pakistan"),
    ("Badshahi Mosque", "Data Darbar"),
    ("Data Darbar", "Anarkali Bazaar"),

    # Central Lahore (Mall Road / Jail Road / Gulberg)
    ("Anarkali Bazaar", "Lahore Zoo"),
    ("Lahore Zoo", "Jilani Park (Race Course)"),
    ("Jilani Park (Race Course)", "Gaddafi Stadium"),
    ("Jilani Park (Race Course)", "Liberty Market"),
    ("Liberty Market", "MM Alam Road"),
    ("Liberty Market", "Gaddafi Stadium"),
    ("Liberty Market", "Kalma Chowk"),
    ("MM Alam Road", "Kalma Chowk"),
    ("Gaddafi Stadium", "Kalma Chowk"),

    # South / Canal / Ferozepur Road / DHA / Bahria
    ("Kalma Chowk", "Punjab University (New Campus)"),
    ("Kalma Chowk", "Packages Mall"),
    ("Punjab University (New Campus)", "Emporium Mall"),
    ("Emporium Mall", "Bahria Town (Grand Jamia Mosque)"),
    ("Emporium Mall", "Packages Mall"),
    ("Packages Mall", "DHA Phase 5 (Penta Square)"),
    ("DHA Phase 5 (Penta Square)", "Dolmen Mall Lahore"),
    ("DHA Phase 5 (Penta Square)", "Allama Iqbal International Airport"),
    ("Dolmen Mall Lahore", "Allama Iqbal International Airport"),
]