import pytest
from fastapi.testclient import TestClient

from api.main import create_app

PASSWORD = "secret-pass"
TRIP = {"pickup": "UET Lahore", "dropoff": "Kalma Chowk"}
RIDE = {"start": "UET Lahore", "end": "Kalma Chowk", "seats": 1}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "test.db")) as client:
        yield client


# signs up and returns the login header for this person
def join(client, number, name, driver=False):
    body = {"cnic": f"35202-000000{number}-1", "name": name, "phone": f"0300000000{number}", "password": PASSWORD}
    token = client.post("/signup", json=body).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    if driver:
        car = {"license_no": f"LIC-{number}", "vehicle": "Corolla", "license_plate": f"LEA-{number}", "capacity": 4}
        assert client.post("/me/driver-profile", json=car, headers=headers).status_code == 201
    return headers


def test_full_demo_through_the_api(client):
    driver = join(client, 1, "Driver", driver=True)
    rider = join(client, 2, "Rider")
    ride = client.post("/rides", json=RIDE, headers=driver).json()
    assert client.get("/find", params=TRIP, headers=rider).json()["rides"][0]["ride_id"] == ride["ride_id"]

    url = f"/rides/{ride['ride_id']}"
    request = client.post(f"{url}/requests", json=TRIP, headers=rider).json()
    assert client.get("/me/status", headers=rider).json()["trip"]["driver_phone"] is None
    accepted = client.post(f"{url}/requests/{request['request_id']}/accept", headers=driver).json()
    assert accepted["status"] == "ACCEPTED" and accepted["fare"] > 0
    assert client.get("/me/status", headers=rider).json()["trip"]["driver_phone"] == "03000000001"
    assert client.post(f"{url}/start", headers=driver).json()["status"] == "IN_PROGRESS"
    assert client.post(f"{url}/complete", headers=driver).status_code == 400  # not there yet
    client.app.state.service.drive_starts.search(ride["ride_id"])["started"] -= 1000  # skip the drive
    assert client.post(f"{url}/complete", headers=driver).json()["status"] == "COMPLETED"
    assert client.get("/me/status", headers=rider).json()["trip"] is None
    assert client.get("/me/history", headers=driver).json()["driven"][0]["passengers"] == 1
    assert client.get("/health").json()["integrity_check"] == ["ok"]


def test_errors_are_readable(client):
    headers = join(client, 1, "First")
    same = client.post("/signup", json={
        "cnic": "35202-0000001-1", "name": "Copy", "phone": "03001111111", "password": PASSWORD})
    assert (same.status_code, same.json()["detail"]) == (409, "This CNIC is already registered.")
    assert client.post("/rides/99/start", headers=headers).status_code == 404


def test_login(client):
    headers = join(client, 1, "First")
    wrong = client.post("/login", json={"cnic": "35202-0000001-1", "password": "not-it-at-all"})
    unknown = client.post("/login", json={"cnic": "35202-9999999-9", "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == 400
    assert wrong.json() == unknown.json()
    good = client.post("/login", json={"cnic": "3520200000011", "password": PASSWORD}).json()
    assert good["user"]["name"] == "First" and "cnic" not in good["user"]

    client.post("/logout", headers=headers)
    assert client.get("/me", headers=headers).status_code == 401


def test_short_password_saves_nothing(client):
    body = {"cnic": "35202-0000001-1", "name": "First", "phone": "03000000001", "password": "short"}
    assert client.post("/signup", json=body).status_code == 400
    assert client.post("/signup", json={**body, "password": PASSWORD}).status_code == 201


def test_nobody_can_use_the_app_without_login(client):
    open_to_all = {"/health", "/locations", "/route", "/roads", "/signup", "/login",
                   "/distances", "/demo-accounts"}
    paths = client.get("/openapi.json").json()["paths"]
    for path, methods in paths.items():
        if path in open_to_all:
            continue
        for method in methods:
            url = path.replace("{ride_id}", "1").replace("{request_id}", "1")
            assert client.request(method, url).status_code == 401, (method, path)


def test_people_cannot_touch_each_others_rides(client):
    driver = join(client, 1, "Driver", driver=True)
    rider = join(client, 2, "Rider")
    other = join(client, 3, "Other", driver=True)
    ride_id = client.post("/rides", json=RIDE, headers=driver).json()["ride_id"]
    request_id = client.post(f"/rides/{ride_id}/requests", json=TRIP, headers=rider).json()["request_id"]
    for action in ("close", "start", "complete", "requests/accept-all",
                   f"requests/{request_id}/accept", f"requests/{request_id}/reject", f"requests/{request_id}/cancel"):
        assert client.post(f"/rides/{ride_id}/{action}", headers=other).status_code == 403, action


def test_page_loads(client):
    assert "SmartRide" in client.get("/").text


def test_two_people_can_share_a_phone_number(client):
    body = {"name": "Sister", "phone": "03000000001", "password": PASSWORD}
    assert client.post("/signup", json={**body, "cnic": "35202-0000001-1"}).status_code == 201
    assert client.post("/signup", json={**body, "cnic": "35202-0000002-1"}).status_code == 201


def test_three_logins_at_the_same_time(client):
    people = [join(client, i, f"Person {i}") for i in (1, 2, 3)]
    names = [client.get("/me", headers=headers).json()["name"] for headers in people]
    assert names == ["Person 1", "Person 2", "Person 3"]
