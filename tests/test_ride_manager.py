from core.ride_manager import RideManager
from core.user_manager import UserManager


def test_full_ride_closes_then_starts():
    users = UserManager()
    rides = RideManager()
    driver = users.register_user("1", "Driver", "0300")
    rider = users.register_user("2", "Rider", "0301")
    users.register_driver(driver.user_id, "LIC1", "Corolla", "LEA-1", 4)

    ride = rides.make_ride(driver, "UET Lahore", "Kalma Chowk", 1)
    request = rides.request_ride(ride.ride_id, rider, "UET Lahore", "Kalma Chowk")
    rides.accept_request(ride.ride_id, request.request_id)
    assert ride.status == "CLOSED"

    rides.startRide(ride.ride_id)
    assert ride.status == "IN_PROGRESS"