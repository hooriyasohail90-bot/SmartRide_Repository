"""Adds made-up people and rides for the demo. Run: uv run python -m api.seed_demo
(main.py also does this by itself when the database is empty.)"""
from api.service import SmartRideService
from data.demo_data import DEMO_DRIVERS, DEMO_PASSWORD, DEMO_PEOPLE


def seed(service: SmartRideService) -> None:
    if service.users.get_user(1) is not None:
        raise SystemExit("The database already has data. Start again with: uv run python main.py --reset")

    ids = [service.sign_up(cnic, name, phone, DEMO_PASSWORD).user_id for name, cnic, phone in DEMO_PEOPLE]
    for person, license_no, car, plate, seats in DEMO_DRIVERS:
        service.register_driver(ids[person], license_no, car, plate, seats)
    ayesha, bilal, omar, zara, sana, hamza = ids

    # a finished trip, so "My trips" isn't empty
    old = service.post_ride(bilal, "Packages Mall", "Badshahi Mosque", 3)
    for rider, pickup in ((zara, "Packages Mall"), (hamza, "Gaddafi Stadium")):
        request = service.send_request(old.ride_id, rider, pickup, "Badshahi Mosque")
        service.accept_request(old.ride_id, request.request_id)
    service.start_ride(old.ride_id)
    service.complete_ride(old.ride_id)

    # open rides across the city
    ride = service.post_ride(ayesha, "UET Lahore", "Emporium Mall", 3)
    service.post_ride(bilal, "UET Lahore", "Kalma Chowk", 3)
    service.post_ride(omar, "Lahore Fort", "DHA Phase 5 (Penta Square)", 3)

    # Hamza already has a seat with Ayesha, and Sana is waiting for an answer
    request = service.send_request(ride.ride_id, hamza, "UET Lahore", "Punjab University (New Campus)")
    service.accept_request(ride.ride_id, request.request_id)
    service.send_request(ride.ride_id, sana, "Lahore Zoo", "Emporium Mall")


if __name__ == "__main__":
    demo = SmartRideService()
    seed(demo)
    demo.close()
    print(f"Demo data added. Every password is {DEMO_PASSWORD}.")
    print("Now run: uv run python main.py")
