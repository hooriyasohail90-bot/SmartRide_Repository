import secrets
import time

from api.auth import check_password, hash_password
from core.map import Map
from core.models import DriverProfile, Ride, RideRequest, User
from core.ride_manager import RideManager
from core.user_manager import UserManager
from core.validation import (
    check_all,
    clean_capacity,
    clean_license_no,
    clean_license_plate,
    clean_name,
    clean_vehicle,
)
from data.database import (
    DEFAULT_DB_PATH,
    SmartRideDatabase,
    normalize_cnic,
    normalize_phone,
)
from data.demo_data import DEMO_PASSWORD, DEMO_PEOPLE
from ds.hashMap import HashMap
from ds.stack import Stack


class SmartRideService:
    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db = SmartRideDatabase(db_path)
        self.map = Map()
        self.users = UserManager()
        self.rides = RideManager(self.map)
        self.decisions = Stack()
        self.sessions = HashMap()  # NEW: login token -> user_id
        self.drive_starts = HashMap()  # NEW: ride_id -> time the ride started

        self.db.init_db()
        self.db.init_mobile_tables()  # NEW
        self.db.hydrate_managers(self.users, self.rides)

    def close(self):
        self.db.close()

    # --- helpers ---

    def _require_user(self, user_id: int) -> User:
        user = self.users.get_user(user_id)
        if user is None:
            raise ValueError(f"User {user_id} not found.")
        return user

    def _require_ride(self, ride_id: int) -> Ride:
        ride = self.rides._get_ride(ride_id)
        if ride is None:
            raise ValueError(f"Ride {ride_id} not found.")
        return ride

    def _require_locations(self, start: str, end: str) -> None:
        if not self.map.graph.has_node(start) or not self.map.graph.has_node(end):
            raise ValueError("Unknown location.")
        if start == end:
            raise ValueError("Start and destination must be different.")

    # --- users ---

    def register_user(self, cnic: str, name: str, phone: str) -> User:
        form = check_all({
            "name": lambda: clean_name(name),
            "cnic": lambda: normalize_cnic(cnic),
            "phone": lambda: normalize_phone(phone),
        })
        with self.db.transaction():
            user_id = self.db.register_user(form["cnic"], form["name"], form["phone"])
            return self.users.register_user(form["cnic"], form["name"], form["phone"], user_id=user_id)

    def register_driver(self, user_id: int, license_no: str, vehicle: str, license_plate: str, capacity: int) -> User:
        user = self._require_user(user_id)
        form = check_all({
            "license_no": lambda: clean_license_no(license_no),
            "vehicle": lambda: clean_vehicle(vehicle),
            "license_plate": lambda: clean_license_plate(license_plate),
            "capacity": lambda: clean_capacity(capacity, vehicle),
        })
        with self.db.transaction():
            self.db.register_driver(user_id, **form)
            self.users.register_driver(
                user_id, form["license_no"], form["vehicle"], form["license_plate"], form["capacity"])
        return user

    # --- rides ---

    def create_ride(self, driver_id: int, start: str, end: str, seats: int) -> Ride:
        driver = self._require_user(driver_id)
        if driver.driver_profile is None:
            raise ValueError("Register as a driver first.")
        self._require_locations(start, end)
        distance, route = self.map.get_route(start, end)
        if distance is None:
            raise ValueError(f"No route found between '{start}' and '{end}'.")

        with self.db.transaction():
            ride_id = self.db.create_ride(driver_id, start, end, distance, seats, route.to_list())
            return self.rides.make_ride(driver, start, end, seats, ride_id=ride_id)

    def search_rides(self, pickup: str, dropoff: str, seats: int = 1) -> list[Ride]:
        self._require_locations(pickup, dropoff)
        return self.rides.search_rides(pickup, dropoff, seats)

    def close_ride(self, ride_id: int) -> Ride:
        ride = self._require_ride(ride_id)
        with self.db.transaction():
            self.db.close_ride(ride_id)
            self.rides.cancel_ride(ride_id)
        return ride

    def start_ride(self, ride_id: int) -> Ride:
        self._require_ride(ride_id)
        with self.db.transaction():
            self.db.start_ride(ride_id)
            return self.rides.startRide(ride_id)

    def complete_ride(self, ride_id: int) -> Ride:
        ride = self._require_ride(ride_id)
        with self.db.transaction():
            self.db.complete_ride(ride_id)
            self.rides.completedRide(ride_id)
        return ride

    # --- requests ---

    def request_ride(self, ride_id: int, rider_id: int, pickup: str, dropoff: str, seats: int = 1) -> RideRequest:
        rider = self._require_user(rider_id)
        self._require_ride(ride_id)
        self._require_locations(pickup, dropoff)
        with self.db.transaction():
            request_id = self.db.request_ride(ride_id, rider_id, pickup, dropoff, seats)
            return self.rides.request_ride(ride_id, rider, pickup, dropoff, seats, request_id)

    def accept_request(self, ride_id: int, request_id: int) -> RideRequest:
        ride = self._require_ride(ride_id)
        with self.db.transaction():
            self.db.accept_request(ride_id, request_id)
            ride_req = self.rides.accept_request(ride_id, request_id)
            self._save_fares(ride)
        self._log("ACCEPTED", ride_id, ride_req)
        return ride_req

    # accepts everyone waiting on this ride together (acceptGroup)
    def accept_all(self, ride_id: int) -> list[RideRequest]:
        ride = self._require_ride(ride_id)
        group = list(ride.request_list)
        if sum(request.seats_needed for request in group) > ride.seats_available:
            raise ValueError("Not enough seats to accept everyone.")
        with self.db.transaction():
            for request in group:
                self.db.accept_request(ride_id, request.request_id)
            self.rides.acceptGroup(ride_id, group)
            self._save_fares(ride)
        for request in group:
            self._log("ACCEPTED", ride_id, request)
        return group

    # After a rejection RideManager looks for another ride. If it finds one, that is a
    # new request in the database, so the request gets a new ID. If not, it waits in the queue.
    def reject_request(self, ride_id: int, request_id: int) -> RideRequest:
        self._require_ride(ride_id)
        with self.db.transaction():
            self.db.reject_request(ride_id, request_id)
            ride_req = self.rides.rejectRequest(ride_id, request_id)
            if ride_req.ride_id is not None:
                self._save_matched_request(ride_req)
        self._log("REJECTED", ride_id, ride_req)
        return ride_req

    def cancel_request(self, ride_id: int, request_id: int) -> None:
        ride = self._require_ride(ride_id)
        with self.db.transaction():
            self.db.cancel_request(ride_id, request_id)
            self.rides.cancel_request(ride_id, request_id)
            self._save_fares(ride)

    # --- waiting queue (in memory only) and group matching ---

    def join_queue(self, rider_id: int, pickup: str, dropoff: str, seats: int = 1) -> RideRequest:
        rider = self._require_user(rider_id)
        for request in self.rides.pending_requests.queue:
            if request.rider_id == rider_id:
                raise ValueError("You are already in the waiting queue.")
        return self.rides.submitRequest(rider, pickup, dropoff, seats)

    def leave_queue(self, rider_id: int) -> None:
        for request in list(self.rides.pending_requests.queue):
            if request.rider_id == rider_id:
                self.rides.pending_requests.queue.delete_node(request)

    def match_groups(self) -> list[tuple[list[RideRequest], Ride]]:
        with self.db.transaction():
            matches = self.rides.matchGroupWithRide()
            for group, ride in matches:
                for request in group:
                    self._save_matched_request(request)
            for request in self.rides.matchWaitingRiders():  # NEW: whoever the groups left out
                self._save_matched_request(request)
        return matches

    # --- helpers for requests ---

    def _save_fares(self, ride: Ride) -> None:
        self.db.update_request_fares({p.request_id: p.fare for p in ride.passengers})

    def _save_matched_request(self, request: RideRequest) -> None:
        assert request.ride_id is not None
        request.request_id = self.db.request_ride(
            request.ride_id, request.rider_id, request.pickup, request.dropoff,
            request.seats_needed, request.fare)
        self.rides._next_request_id = max(self.rides._next_request_id, request.request_id + 1)

    # newest driver decision is on top of the stack
    def _log(self, decision: str, ride_id: int, request: RideRequest) -> None:
        self.decisions.Push({"decision": decision, "ride_id": ride_id, "rider_name": request.rider_name})

    # =================================================================
    # NEW FUNCTIONS (added for the mobile app)
    # Everything above this line works the same as before.
    # =================================================================

    # --- login ---

    def sign_up(self, cnic: str, name: str, phone: str, password: str) -> User:
        form = check_all({
            "name": lambda: clean_name(name),
            "cnic": lambda: normalize_cnic(cnic),
            "phone": lambda: normalize_phone(phone),
            "password": lambda: hash_password(password),  # checks the length first
        })
        with self.db.transaction():
            user = self.register_user(cnic, name, phone)
            self.db.save_password(user.user_id, form["password"])
        return user

    # returns a random token. The browser sends it with every request to show who it is.
    def log_in(self, cnic: str, password: str) -> str:
        account = self.db.get_account(normalize_cnic(cnic))
        if account is None or not check_password(password, account["password_hash"]):
            raise ValueError("Wrong CNIC or password.")
        token = secrets.token_urlsafe(32)
        self.sessions.insert(token, account["user_id"])
        return token

    def log_out(self, token: str) -> None:
        self.sessions.delete(token)

    def user_for_token(self, token: str) -> User | None:
        user_id = self.sessions.search(token)
        return None if user_id is None else self.users.get_user(user_id)

    # --- one trip at a time ---

    def _require_free(self, user_id: int) -> None:
        if self.rides.active_ride_of(user_id) is not None:
            raise ValueError("Finish or cancel your current ride first.")
        if self.rides.active_request_of(user_id) is not None:
            raise ValueError("You already have a ride. Cancel it first.")
        if self.rides.waiting_request_of(user_id) is not None:
            raise ValueError("Leave the waiting list first.")

    # create_ride + the one-ride rule, then waiting riders are matched to the new ride
    def post_ride(self, driver_id: int, start: str, end: str, seats: int) -> Ride:
        self._require_free(driver_id)
        ride = self.create_ride(driver_id, start, end, seats)
        self.match_groups()
        return ride

    # request_ride + the one-trip rule
    def send_request(self, ride_id: int, rider_id: int, pickup: str, dropoff: str, seats: int = 1) -> RideRequest:
        self._require_free(rider_id)
        return self.request_ride(ride_id, rider_id, pickup, dropoff, seats)

    # join_queue + the one-trip rule
    def wait_for_ride(self, rider_id: int, pickup: str, dropoff: str, seats: int = 1) -> RideRequest:
        self._require_free(rider_id)
        request = self.join_queue(rider_id, pickup, dropoff, seats)
        self.match_groups()  # a ride may have been posted a moment ago
        return request
    
    # --- what the app shows right now (it asks for this every few seconds) ---

    def get_status(self, user_id: int) -> dict:
        ride = self.rides.active_ride_of(user_id)
        request = self.rides.active_request_of(user_id)
        waiting = self.rides.waiting_request_of(user_id)
        return {
            "ride": None if ride is None else self._driver_view(ride),
            "trip": None if request is None else self._rider_view(request),
            "waiting": None if waiting is None else waiting.to_dict(),
        }

    # phone numbers are only shared after the driver accepts
    def _driver_view(self, ride: Ride) -> dict:
        passengers = []
        for passenger in ride.passengers:
            phone = self._require_user(passenger.rider_id).phone
            passengers.append({**passenger.to_dict(), "phone": phone})
        return {
            **ride.to_dict(),
            "requests": [request.to_dict() for request in ride.request_list],
            "passengers": passengers,
            "drive": self._drive(ride),
        }

    def _rider_view(self, request: RideRequest) -> dict:
        assert request.ride_id is not None
        ride = self._require_ride(request.ride_id)
        accepted = request.status == "ACCEPTED"
        return {
            **request.to_dict(),
            "max_fare": self.rides.max_fare(request.pickup, request.dropoff),
            "ride": {**ride.to_dict(), "drive": self._drive(ride)},
            "driver_phone": ride.driver.phone if accepted else None,
        }

    # --- history ---

    def get_history(self, user_id: int) -> dict:
        user = self._require_user(user_id)
        driven = []
        decisions = []
        if isinstance(user.driver_profile, DriverProfile):
            driven = self.db.get_rides_for_driver(user_id)
            my_rides = {ride["ride_id"] for ride in driven}
            decisions = [d for d in self.decisions.stack if d["ride_id"] in my_rides][:5]
        return {
            "taken": self.db.get_requests_for_rider(user_id),
            "driven": driven,
            "decisions": decisions,
        }

    # --- finding a ride ---

    # how far every place is from here, by our own Dijkstra
    def get_distances(self, start: str) -> dict[str, float]:
        if not self.map.graph.has_node(start):
            raise ValueError("Unknown location.")
        distances = {}
        for name in self.map.graph.nodes:
            distance, _ = self.map.get_route(start, name)
            if name != start and distance is not None:
                distances[name] = distance
        return distances

    # search_rides (best match first) with the fare this rider would pay on each ride
    def find_rides(self, rider_id: int, pickup: str, dropoff: str, seats: int = 1) -> list[dict]:
        rider = self._require_user(rider_id)
        return [
            {
                **ride.to_dict(),
                "riders": len(ride.passengers),
                "fare": self.rides.estimate_fare(ride, rider, pickup, dropoff, seats),
            }
            for ride in self.search_rides(pickup, dropoff, seats)
            if ride.driver.user_id != rider_id
        ]

    # --- demo ---

    # There is no GPS, so the car is simulated. The timeline says when it reaches and
    # leaves every stop. It is made once, when the ride starts, so all phones agree.
    SECONDS_PER_KM = 2
    SECONDS_AT_STOP = 5  # the car waits this long where someone gets in or out

    def _drive(self, ride: Ride) -> dict | None:
        if ride.status != "IN_PROGRESS":
            return None
        drive = self.drive_starts.search(ride.ride_id)
        if drive is None:
            drive = {"started": time.time(), "timeline": self._make_timeline(ride)}
            self.drive_starts.insert(ride.ride_id, drive)
        return drive

    def _make_timeline(self, ride: Ride) -> list[dict]:
        busy_stops = {p.pickup for p in ride.passengers} | {p.dropoff for p in ride.passengers}
        timeline = []
        clock = 0.0
        previous = None
        for stop in ride.route:
            name = stop["name"]
            if previous is not None:
                clock += (self.map.get_route(previous, name)[0] or 0) * self.SECONDS_PER_KM
            arrive = clock
            if name in busy_stops:
                clock += self.SECONDS_AT_STOP
            timeline.append({"name": name, "arrive": arrive, "leave": clock})
            previous = name
        return timeline

    def _is_picked_up(self, ride: Ride, request_id: int) -> bool:
        drive = self._drive(ride)
        if drive is None:
            return False
        seconds = time.time() - drive["started"]
        pickup = next((p.pickup for p in ride.passengers if p.request_id == request_id), None)
        return any(stop["name"] == pickup and seconds >= stop["leave"] for stop in drive["timeline"])

    # cancel_request + the pickup rule: a rider can cancel until the car leaves their pickup
    def cancel_trip(self, ride_id: int, request_id: int) -> None:
        if self._is_picked_up(self._require_ride(ride_id), request_id):
            raise ValueError("You can't cancel after you've been picked up.")
        self.cancel_request(ride_id, request_id)
        self.match_groups()  # the free seat may suit someone who is waiting

    # complete_ride + the arrival rule: a driver can't stop halfway with people in the car
    def end_ride(self, ride_id: int) -> Ride:
        ride = self._require_ride(ride_id)
        drive = self._drive(ride)
        if drive is not None and ride.passengers:
            if time.time() - drive["started"] < drive["timeline"][-1]["arrive"]:
                raise ValueError("You can end the ride when you reach the last stop.")
        return self.complete_ride(ride_id)
    
    # the demo people that exist in this database, for the one-tap login
    def get_demo_accounts(self) -> list[dict]:
        accounts = []
        for _, cnic, _ in DEMO_PEOPLE:
            account = self.db.get_account(cnic)
            if account is None:
                continue
            user = self._require_user(account["user_id"])
            accounts.append({
                "name": user.name,
                "cnic": cnic,
                "password": DEMO_PASSWORD,
                "is_driver": user.driver_profile is not None,
            })
        return accounts
