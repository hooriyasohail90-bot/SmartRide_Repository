"""NEW FILE: made-up people for the demo. The login screen can fill these in with one tap."""

DEMO_PASSWORD = "demo1234"

# (name, CNIC, mobile number). Sana and Hamza share a number on purpose: the CNIC is what must be unique.
DEMO_PEOPLE = [
    ("Ayesha Malik", "35202-1111111-1", "0300-1111111"),
    ("Bilal Ahmed", "35202-2222222-2", "0300-2222222"),
    ("Omar Sheikh", "35202-3333333-3", "0300-3333333"),
    ("Zara Khan", "35202-4444444-4", "0300-4444444"),
    ("Sana Tariq", "35202-5555555-5", "0300-5555555"),
    ("Hamza Tariq", "35202-6666666-6", "0300-5555555"),
]

# (person in the list above, license number, car, plate, seats)
DEMO_DRIVERS = [
    (0, "LHR-1001", "Toyota Corolla", "LEA-1001", 4),
    (1, "LHR-1002", "Honda City", "LEB-2002", 4),
    (2, "LHR-1003", "Suzuki Cultus", "LEC-3003", 3),
]
