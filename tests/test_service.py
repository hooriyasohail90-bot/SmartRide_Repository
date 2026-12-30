import sqlite3
import time

import pytest

from api.service import SmartRideService
from data.map_data import NODES

START = "UET Lahore"
MIDDLE = "Jilani Park (Race Course)"
END = "Kalma Chowk"


@pytest.fixture
def service(tmp_path):
    service = SmartRideService(tmp_path / "test.db")
    for i in range(6):
        service.register_user(f"35202-000000{i}-1", f"User {"ABCDEF"[i]}", f"0300000000{i}")
    service.register_driver(1, "LHR-1001", "Toyota Corolla", "lea-1001", 4)
    service.register_driver(2, "LHR-1002", "Honda City", "lea-1002", 4)
    yield service
    service.close()


def saved_status(service, request_id):
    row = service.db.conn.execute(
        "SELECT status FROM ride_requests WHERE request_id = ?;", (request_id,)).fetchone()
    return row["status"]


def test_everything_survives_restart(service):
    ride = service.create_ride(1, START, END, 3)
    accepted = service.request_ride(ride.ride_id, 3, START, END)
    service.request_ride(ride.ride_id, 4, START, MIDDLE)
    service.accept_request(ride.ride_id, accepted.request_id)

    again = SmartRideService(service.db.db_path)
    loaded = again._require_ride(ride.ride_id)
    assert loaded.to_dict() == ride.to_dict()
    assert [r.to_dict() for r in loaded.passengers] == [r.to_dict() for r in ride.passengers]
    assert [r.to_dict() for r in loaded.request_list] == [r.to_dict() for r in ride.request_list]
    again.close()


def test_failed_save_changes_nothing(service):
    with pytest.raises(sqlite3.IntegrityError):
        service.register_user("35202-0000000-1", "Same CNIC", "03009999999")
    assert service.users.get_user(7) is None

    ride = service.create_ride(1, START, END, 3)
    with pytest.raises(ValueError):
        service.request_ride(ride.ride_id, 3, END, START)  # wrong direction
    assert service.db.get_requests_for_ride(ride.ride_id) == []


def test_fares_are_split_by_distance_and_saved(service):
    ride = service.create_ride(1, START, END, 3)
    far = service.request_ride(ride.ride_id, 3, START, END)
    near = service.request_ride(ride.ride_id, 4, START, MIDDLE)
    service.accept_request(ride.ride_id, far.request_id)
    alone = far.fare
    service.accept_request(ride.ride_id, near.request_id)

    assert near.fare < far.fare < alone
    assert far.fare + near.fare == pytest.approx(alone)
    saved = {r["request_id"]: r["fare"] for r in service.db.get_requests_for_ride(ride.ride_id)}
    assert saved == {far.request_id: far.fare, near.request_id: near.fare}


def test_cancel_reopens_a_full_ride(service):
    ride = service.create_ride(1, START, END, 1)
    request = service.request_ride(ride.ride_id, 3, START, END)
    service.accept_request(ride.ride_id, request.request_id)
    assert ride.status == "CLOSED"
    service.cancel_request(ride.ride_id, request.request_id)
    assert ride.status == "OPEN" and ride.seats_available == 1


def test_rejected_rider_moves_to_another_driver(service):
    first = service.create_ride(1, START, END, 3)
    second = service.create_ride(2, START, END, 3)
    old_id = service.request_ride(first.ride_id, 3, START, END).request_id
    request = service.reject_request(first.ride_id, old_id)
    assert request.ride_id == second.ride_id
    assert saved_status(service, old_id) == "REJECTED"
    assert saved_status(service, request.request_id) == "PENDING"


def test_rejected_rider_waits_if_already_on_the_other_ride(service):
    first = service.create_ride(1, START, END, 3)
    second = service.create_ride(2, START, END, 3)
    service.request_ride(second.ride_id, 3, START, END)
    request = service.request_ride(first.ride_id, 3, START, END)
    service.reject_request(first.ride_id, request.request_id)
    assert request.ride_id is None
    assert request in service.rides.pending_requests.queue


def test_group_match_from_queue_then_accept_all(service):
    ride = service.create_ride(1, START, END, 3)
    for rider_id in (3, 4, 5):
        service.join_queue(rider_id, START, END)
    matches = service.match_groups()
    assert len(matches) == 1
    assert service.rides.pending_requests.is_empty()
    service.accept_all(ride.ride_id)
    assert ride.status == "CLOSED" and len(ride.passengers) == 3


def test_ride_lifecycle(service):
    ride = service.create_ride(1, START, END, 2)
    with pytest.raises(ValueError):
        service.start_ride(ride.ride_id)  # no passengers yet
    request = service.request_ride(ride.ride_id, 3, START, END)
    service.accept_request(ride.ride_id, request.request_id)
    service.start_ride(ride.ride_id)
    service.complete_ride(ride.ride_id)
    assert ride.status == "COMPLETED"


# --- NEW: one trip at a time ---

def test_driver_can_only_have_one_active_ride(service):
    ride = service.post_ride(1, START, END, 1)
    with pytest.raises(ValueError):
        service.post_ride(1, START, MIDDLE, 1)
    with pytest.raises(sqlite3.IntegrityError):  # the database stops it too
        service.create_ride(1, START, MIDDLE, 1)

    request = service.send_request(ride.ride_id, 3, START, END)
    service.accept_request(ride.ride_id, request.request_id)
    for step in (service.start_ride, service.complete_ride):  # full, then on the way
        with pytest.raises(ValueError):
            service.post_ride(1, START, END, 1)
        step(ride.ride_id)
    second = service.post_ride(1, START, END, 1)
    service.close_ride(second.ride_id)
    assert service.post_ride(1, START, END, 1).status == "OPEN"


def test_rider_can_only_have_one_trip(service):
    first = service.post_ride(1, START, END, 3)
    second = service.post_ride(2, START, END, 3)
    request = service.send_request(first.ride_id, 3, START, END)
    with pytest.raises(ValueError):
        service.send_request(second.ride_id, 3, START, END)
    with pytest.raises(ValueError):
        service.wait_for_ride(3, START, END)
    service.cancel_request(first.ride_id, request.request_id)
    assert service.send_request(second.ride_id, 3, START, END).status == "PENDING"


def test_waiting_rider_is_matched_when_a_ride_is_posted(service):
    service.wait_for_ride(3, START, MIDDLE)
    ride = service.post_ride(1, START, END, 3)
    assert service.get_status(3)["trip"]["ride_id"] == ride.ride_id
    assert service.get_status(3)["waiting"] is None


def test_declined_rider_is_not_sent_back_to_the_same_driver(service):
    first = service.post_ride(1, START, END, 3)
    request = service.send_request(first.ride_id, 3, START, END)
    service.reject_request(first.ride_id, request.request_id)
    service.post_ride(2, END, START, 3)  # going the other way
    assert service.get_status(3)["trip"] is None
    assert service.get_status(3)["waiting"] is not None


def test_password_is_not_saved_as_text(service):
    service.sign_up("35202-7777777-1", "New User", "03007777777", "my-password")
    saved = service.db.get_account("35202-7777777-1")["password_hash"]
    assert "my-password" not in saved
    assert service.user_for_token(service.log_in("35202-7777777-1", "my-password")).name == "New User"


def test_estimate_is_the_fare_the_rider_really_gets(service):
    ride = service.post_ride(1, START, END, 3)
    first = service.send_request(ride.ride_id, 3, START, MIDDLE)
    service.accept_request(ride.ride_id, first.request_id)
    fare_before = first.fare
    estimate = service.find_rides(4, START, END, 2)[0]["fare"]
    assert first.fare == fare_before  # looking changes nothing
    second = service.send_request(ride.ride_id, 4, START, END, 2)
    service.accept_request(ride.ride_id, second.request_id)
    assert second.fare == pytest.approx(estimate)


def test_demo_data_and_all_distances(service, tmp_path):
    from api.seed_demo import seed

    demo = SmartRideService(tmp_path / "demo.db")
    seed(demo)
    accounts = demo.get_demo_accounts()
    assert [account["is_driver"] for account in accounts] == [True] * 3 + [False] * 3
    assert demo.log_in(accounts[0]["cnic"], accounts[0]["password"])
    assert len(demo.get_distances(START)) == len(NODES) - 1  # every other place on our map
    demo.close()


# --- NEW: waiting list and pickup rules ---

def test_one_rider_going_elsewhere_does_not_block_the_others(service):
    service.wait_for_ride(3, START, END)
    service.wait_for_ride(4, START, "Emporium Mall")  # grouped with rider 3, but goes further
    service.post_ride(1, START, END, 3)
    assert service.get_status(3)["trip"] is not None
    assert service.get_status(4)["waiting"] is not None
    service.post_ride(2, START, "Emporium Mall", 3)
    assert service.get_status(4)["trip"] is not None


def test_a_freed_seat_goes_to_the_waiting_list(service):
    ride = service.post_ride(1, START, END, 1)
    request = service.send_request(ride.ride_id, 3, START, END)
    service.accept_request(ride.ride_id, request.request_id)
    service.wait_for_ride(4, START, END)
    service.cancel_trip(ride.ride_id, request.request_id)
    assert service.get_status(4)["trip"]["ride_id"] == ride.ride_id


# moves the simulated car to the moment it reaches or leaves a stop
def drive_to(service, ride, stop_name, moment):
    drive = service._drive(ride)
    stop = next(s for s in drive["timeline"] if s["name"] == stop_name)
    drive["started"] = time.time() - stop[moment] - 0.01


def test_rider_can_cancel_until_picked_up(service):
    ride = service.post_ride(1, START, END, 2)
    first = service.send_request(ride.ride_id, 3, START, END)
    second = service.send_request(ride.ride_id, 4, MIDDLE, END)
    service.accept_all(ride.ride_id)
    service.start_ride(ride.ride_id)
    drive_to(service, ride, START, "leave")
    with pytest.raises(ValueError):
        service.cancel_trip(ride.ride_id, first.request_id)  # already in the car
    service.cancel_trip(ride.ride_id, second.request_id)     # the car isn't there yet
    assert saved_status(service, second.request_id) == "CANCELLED"
    assert ride.status == "IN_PROGRESS" and ride.passengers == [first]


def test_driver_can_only_end_at_the_last_stop(service):
    ride = service.post_ride(1, START, END, 2)
    request = service.send_request(ride.ride_id, 3, START, END)
    service.accept_request(ride.ride_id, request.request_id)
    service.start_ride(ride.ride_id)
    with pytest.raises(ValueError):
        service.end_ride(ride.ride_id)
    with pytest.raises(ValueError):
        service.close_ride(ride.ride_id)
    drive_to(service, ride, END, "arrive")
    assert service.end_ride(ride.ride_id).status == "COMPLETED"
