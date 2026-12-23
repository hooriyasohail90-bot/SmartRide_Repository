from core.map import Map
from ds.linkedlist import LinkedList


class User:
    def __init__(self, user_id: int, cnic, name: str, phone: str):
        self.user_id = user_id
        self.cnic = cnic
        self.name = name
        self.phone = phone
        self.driver_profile: DriverProfile | None = None 
    
    def set_driver_profile (self, driver_profile: DriverProfile):
        self.driver_profile = driver_profile
        return 


class DriverProfile:
    def __init__(self, driver_license_no: str, vehicle: str, license_plate: str, capacity: int):
        self.license_no = driver_license_no
        self.vehicle = vehicle
        self.license_plate = license_plate
        self.capacity = capacity


class Ride:
    def __init__(self, map_service: Map, ride_id: int, driver: User, start: str, end: str, seats_available: int):
        self.ride_id = ride_id
        self.driver = driver
        self.start = start
        self.end = end
        self.total_dist_km, self.route = map_service.get_route(start, end)
        self.seats_available = seats_available
        self.request_list = LinkedList()
        self.passengers = []
        self.status = "OPEN"

    def to_dict(self) -> dict:
        """Clean JSON-ready representation for FastAPI and frontend."""
        return {
            "ride_id": self.ride_id,
            "driver_id": self.driver.user_id,
            "driver_name": self.driver.name,
            "vehicle": self.driver.driver_profile.vehicle if isinstance(self.driver.driver_profile, DriverProfile) else None,
            "license_plate": self.driver.driver_profile.license_plate if isinstance(self.driver.driver_profile, DriverProfile) else None,
            "start": self.start,
            "end": self.end,
            "total_dist_km": self.total_dist_km,
            "seats_available": self.seats_available,
            "stops": self.route.to_list(),
            "status": self.status,
        }
        
class RideRequest:
    def __init__(
        self,
        request_id: int,
        rider: User,
        pickup: str,
        dropoff: str,  
        ride_id: int | None = None,     
        seats_needed: int = 1,
        fare: float = 0.0,
        status: str = "PENDING",
    ):
        self.request_id = request_id
        self.ride_id = ride_id
        self.rider_id = rider.user_id
        self.rider_name = rider.name
        self.pickup = pickup
        self.dropoff = dropoff
        self.rejectedRide_ids = []
        self.seats_needed = seats_needed
        self.fare = fare
        self.status = status

    def to_dict(self) -> dict:
        return {
            "request_id": self.request_id,
            "ride_id": self.ride_id,
            "rider_id": self.rider_id,
            "rider_name": self.rider_name,
            "pickup": self.pickup,
            "dropoff": self.dropoff,
            "rejectedRide_ids":self.rejectedRide_ids,
            "seats_needed": self.seats_needed,
            "fare": self.fare,
            "status": self.status,
        }