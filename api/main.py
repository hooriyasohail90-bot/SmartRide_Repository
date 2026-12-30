import sqlite3
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api.auth import LoggedIn, get_token, require_driver_of, require_own_request
from api.service import SmartRideService
from core.models import DriverProfile, User
from core.validation import InvalidForm
from data.car_data import CARS
from data.database import DEFAULT_DB_PATH
from data.map_data import EDGES, PLACE_TYPES

UI_FOLDER = Path(__file__).resolve().parent.parent / "ui"

# The database reports broken UNIQUE rules by column name, so turn those into plain messages.
FRIENDLY_ERRORS = {
    "users.cnic": "This CNIC already has an account. Log in instead.",
    "driver_profiles.user_id": "You are already registered as a driver.",
    "driver_profiles.license_no": "This license number is already registered.",
    "driver_profiles.license_plate": "This number plate is already registered.",
    "ride_requests.ride_id": "You already have a request on this ride.",
    "CHECK constraint failed": "One of the values is not valid. Please check the form.",
}


# --- what the browser sends us (FastAPI checks these before our code runs) ---

class DriverIn(BaseModel):
    license_no: str
    vehicle: str
    license_plate: str
    capacity: int = Field(ge=1, le=20)


class RideIn(BaseModel):
    start: str
    end: str
    seats: int = Field(ge=1, le=20)


class RequestIn(BaseModel):
    pickup: str
    dropoff: str
    seats: int = Field(default=1, ge=1, le=20)


# NEW
class SignUpIn(BaseModel):
    cnic: str
    name: str
    phone: str
    password: str


# NEW
class LoginIn(BaseModel):
    cnic: str
    password: str


# CNIC is left out on purpose: the browser never needs it back
def user_to_dict(user: User) -> dict:
    driver = None
    if isinstance(user.driver_profile, DriverProfile):
        driver = {
            "vehicle": user.driver_profile.vehicle,
            "license_plate": user.driver_profile.license_plate,
            "capacity": user.driver_profile.capacity,
        }
    return {"user_id": user.user_id, "name": user.name, "phone": user.phone, "driver": driver}


def create_app(db_path=DEFAULT_DB_PATH) -> FastAPI:
    # runs once when the server starts, and the part after yield when it stops
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.service = SmartRideService(db_path)
        yield
        app.state.service.close()

    app = FastAPI(title="SmartRide", lifespan=lifespan)

    def service() -> SmartRideService:
        return app.state.service

    # NEW: the ride, but only if the logged-in user is its driver
    def my_ride(ride_id: int, user: User) -> int:
        require_driver_of(service()._require_ride(ride_id), user)
        return ride_id

    # --- errors: ValueError -> 400, database rule broken -> 409 ---

    @app.exception_handler(ValueError)
    async def value_error(request: Request, error: ValueError):
        status = 404 if str(error).endswith("not found.") else 400
        errors = error.errors if isinstance(error, InvalidForm) else {}
        return JSONResponse({"detail": str(error), "errors": errors}, status_code=status)

    @app.exception_handler(sqlite3.IntegrityError)
    async def integrity_error(request: Request, error: sqlite3.IntegrityError):
        message = str(error)
        errors = {}
        for key, friendly in FRIENDLY_ERRORS.items():
            if key in message:
                message = friendly
                errors = {key.split(".")[-1]: friendly}
                break
        return JSONResponse({"detail": message, "errors": errors}, status_code=409)

    # The routes are "async def" so they run one at a time and never
    # change the data structures at the same moment.
    #
    # CHANGED: routes with "user: LoggedIn" need a login. The user comes from the
    # login token, so nobody can act as someone else by sending a different ID.

    @app.get("/health")
    async def health():
        return {"status": "ok", **service().db.check_integrity()}

    @app.get("/locations")
    async def locations():
        return [
            {"name": name, "lat": lat, "lon": lon, "type": PLACE_TYPES.get(name, "area")}
            for name, (lat, lon) in service().map.graph.nodes.items()
        ]

    @app.get("/route")
    async def route(start: str, end: str):
        service()._require_locations(start, end)
        distance, stops = service().map.get_route(start, end)
        return {
            "distance_km": distance,
            "stops": stops.to_list(),
            "max_fare": service().rides.max_fare(start, end),
        }

    # --- rides ---

    @app.post("/rides", status_code=201)
    async def create_ride(body: RideIn, user: LoggedIn):
        return service().post_ride(user.user_id, body.start, body.end, body.seats).to_dict()

    @app.post("/rides/{ride_id}/close")
    async def close_ride(ride_id: int, user: LoggedIn):
        return service().close_ride(my_ride(ride_id, user)).to_dict()

    @app.post("/rides/{ride_id}/start")
    async def start_ride(ride_id: int, user: LoggedIn):
        return service().start_ride(my_ride(ride_id, user)).to_dict()

    @app.post("/rides/{ride_id}/complete")
    async def complete_ride(ride_id: int, user: LoggedIn):
        return service().end_ride(my_ride(ride_id, user)).to_dict()
    
    # --- requests ---

    @app.post("/rides/{ride_id}/requests", status_code=201)
    async def request_ride(ride_id: int, body: RequestIn, user: LoggedIn):
        return service().send_request(
            ride_id, user.user_id, body.pickup, body.dropoff, body.seats).to_dict()

    @app.post("/rides/{ride_id}/requests/accept-all")
    async def accept_all(ride_id: int, user: LoggedIn):
        return [request.to_dict() for request in service().accept_all(my_ride(ride_id, user))]

    @app.post("/rides/{ride_id}/requests/{request_id}/accept")
    async def accept_request(ride_id: int, request_id: int, user: LoggedIn):
        return service().accept_request(my_ride(ride_id, user), request_id).to_dict()

    @app.post("/rides/{ride_id}/requests/{request_id}/reject")
    async def reject_request(ride_id: int, request_id: int, user: LoggedIn):
        return service().reject_request(my_ride(ride_id, user), request_id).to_dict()

    @app.post("/rides/{ride_id}/requests/{request_id}/cancel")
    async def cancel_request(ride_id: int, request_id: int, user: LoggedIn):
        require_own_request(service()._require_ride(ride_id), request_id, user)
        service().cancel_trip(ride_id, request_id)
        return {"status": "CANCELLED"}

    # --- waiting queue (riders are matched when a driver posts a ride) ---

    @app.post("/queue", status_code=201)
    async def join_queue(body: RequestIn, user: LoggedIn):
        return service().wait_for_ride(user.user_id, body.pickup, body.dropoff, body.seats).to_dict()

    @app.delete("/queue")
    async def leave_queue(user: LoggedIn):
        service().leave_queue(user.user_id)
        return {"status": "ok"}

    # =================================================================
    # NEW ROUTES (added for the mobile app)
    # =================================================================

    # --- login ---

    @app.post("/signup", status_code=201)
    async def sign_up(body: SignUpIn):
        user = service().sign_up(body.cnic, body.name, body.phone, body.password)
        return {"token": service().log_in(body.cnic, body.password), "user": user_to_dict(user)}

    @app.post("/login")
    async def log_in(body: LoginIn):
        token = service().log_in(body.cnic, body.password)
        user = service().user_for_token(token)
        assert user is not None
        return {"token": token, "user": user_to_dict(user)}

    @app.post("/logout")
    async def log_out(request: Request, user: LoggedIn):
        service().log_out(get_token(request))
        return {"status": "ok"}

    # --- the logged-in user ---

    @app.get("/me")
    async def me(user: LoggedIn):
        return user_to_dict(user)

    @app.post("/me/driver-profile", status_code=201)
    async def make_driver_profile(body: DriverIn, user: LoggedIn):
        return user_to_dict(service().register_driver(
            user.user_id, body.license_no, body.vehicle, body.license_plate, body.capacity))

    @app.get("/cars")
    async def cars(user: LoggedIn):
        return CARS

    @app.get("/me/status")
    async def my_status(user: LoggedIn):
        return {**service().get_status(user.user_id), "now": time.time()}

    @app.get("/me/history")
    async def my_history(user: LoggedIn):
        return service().get_history(user.user_id)

    # --- finding a ride ---

    @app.get("/find")
    async def find_rides(pickup: str, dropoff: str, user: LoggedIn, seats: int = 1):
        return {
            "max_fare": service().rides.max_fare(pickup, dropoff),
            "rides": service().find_rides(user.user_id, pickup, dropoff, seats),
        }

    @app.get("/distances")
    async def distances(start: str):
        return service().get_distances(start)

    # made-up people only, so the login screen can fill them in
    @app.get("/demo-accounts")
    async def demo_accounts():
        return service().get_demo_accounts()

    # the graph's edges, drawn on the map when there is no internet for street tiles
    @app.get("/roads")
    async def roads():
        return EDGES

    # the UI goes last, so it doesn't hide the routes above
    app.mount("/", StaticFiles(directory=UI_FOLDER, html=True), name="ui")
    return app


app = create_app()
