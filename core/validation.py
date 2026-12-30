import re
from typing import Any, Callable

from data.car_data import CARS

LICENSE_FORMAT = r"[A-Z]{2,3}-[0-9]{4,8}"


class InvalidForm(ValueError):
    def __init__(self, errors: dict[str, str]):
        super().__init__(next(iter(errors.values())))
        self.errors = errors


def check_all(checks: dict[str, Callable[[], Any]]) -> dict[str, Any]:
    cleaned = {}
    errors = {}
    for field, check in checks.items():
        try:
            cleaned[field] = check()
        except ValueError as error:
            errors[field] = str(error)
    if errors:
        raise InvalidForm(errors)
    return cleaned


def clean_name(name: str) -> str:
    clean = " ".join(name.split())
    if not 2 <= len(clean) <= 100:
        raise ValueError("Enter your full name.")
    if not re.fullmatch(r"[^\W\d_]+(?:[ .'’-]+[^\W\d_]+)*\.?", clean):
        raise ValueError("A name can only have letters.")
    return clean


def clean_license_no(license_no: str) -> str:
    clean = re.sub(r"\s", "", license_no).upper()
    if not re.fullmatch(LICENSE_FORMAT, clean):
        raise ValueError("Use the format LHR-12345.")
    return clean


# lea 1234 and LEA-1234 are the same plate
def clean_license_plate(license_plate: str) -> str:
    clean = license_plate.strip().upper()
    match = re.fullmatch(r"([A-Z]{2,3})[ -]?(?:([0-9]{2})[ -])?([0-9]{3,4})", clean)
    if match is None:
        raise ValueError("Use the format LEA-1234 or LEA-12-1234.")
    return "-".join(part for part in match.groups() if part)


def seats_of(vehicle: str) -> int | None:
    for make, models in CARS.items():
        for model, seats in models.items():
            if f"{make} {model}" == vehicle:
                return seats
    return None


def clean_vehicle(vehicle: str) -> str:
    clean = " ".join(vehicle.split())
    if seats_of(clean) is None:
        raise ValueError("Choose your car from the list.")
    return clean


def clean_capacity(capacity: int, vehicle: str) -> int:
    seats = seats_of(" ".join(vehicle.split()))
    if capacity < 1 or (seats is not None and capacity > seats):
        raise ValueError(f"This car has 1 to {seats or 1} passenger seats.")
    return capacity
