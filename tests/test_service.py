import sqlite3

import pytest

from api.service import SmartRideService


def test_users_and_rides_survive_restart(tmp_path):
    path = tmp_path / "test.db"
    service = SmartRideService(path)
    driver = service.register_user("3520212345671", "Driver One", "+923001234567")
    service.register_driver(driver.user_id, "LIC12345", "Corolla", "lea-1234", 4)
    ride = service.create_ride(driver.user_id, "UET Lahore", "Kalma Chowk", 3)
    before = ride.to_dict()
    service.close()

    service = SmartRideService(path)
    after = service.rides._get_ride(ride.ride_id)
    assert after is not None
    assert after.to_dict() == before
    service.close()


def test_duplicate_cnic_is_not_saved_anywhere(tmp_path):
    service = SmartRideService(tmp_path / "test.db")
    service.register_user("3520212345671", "First", "03001234567")
    with pytest.raises(sqlite3.IntegrityError):
        service.register_user("3520212345671", "Second", "03007654321")
    assert service.users.get_user(2) is None
    service.close()