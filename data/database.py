"""
SmartRide SQLite Database Layer (data/database.py)

Design notes:
- Uses Python's built-in sqlite3 (zero extra dependencies) with STRICT tables
  (SQLite 3.37+; Python 3.14 ships with SQLite 3.49+/3.50+).
- SQLite does not support server-side SQL stored procedures (CREATE PROCEDURE).
  Instead, SmartRideDatabase provides atomic, transactional Python methods
  using BEGIN IMMEDIATE / COMMIT / ROLLBACK (with SAVEPOINT nesting), paired
  with database-level CHECK constraints, foreign keys, partial unique indexes,
  and triggers so invariants hold even if SQL is run directly outside Python.
- Normalized to 3NF:
  * locations       — lookup table seeded from data.map_data.NODES
  * users           — riders and drivers (unique CNIC & canonical phone)
  * driver_profiles — 1-to-0..1 extension of users
  * rides           — references driver_profiles(user_id) and locations(name)
  * ride_stops      — 1NF ordered stop list replacing route_json
  * ride_requests   — references rides(ride_id), users(user_id), locations(name)
"""

from __future__ import annotations

import re
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Sequence

from core.models import DriverProfile, Ride, RideRequest, User
from data.map_data import NODES
from ds.doublylinkedlist import DoublyLinkedList

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "smartride.db"

VALID_RIDE_STATUSES = ("OPEN", "CLOSED", "IN_PROGRESS", "COMPLETED")
VALID_REQUEST_STATUSES = ("PENDING", "ACCEPTED", "NOT_ACCEPTED", "REJECTED", "CANCELLED")

CNIC_RE = re.compile(r"^[1-9][0-9]{4}-[0-9]{7}-[0-9]$")
PHONE_LOCAL_RE = re.compile(r"^03[0-9]{9}$")
PHONE_INTL_RE = re.compile(r"^(?:\+92|0092|92)(3[0-9]{9})$")

SCHEMA_SQL = """
-- =========================================================================
-- 1. TABLES (STRICT typing, 3NF normalization, PK/FK/UNIQUE/CHECK rules)
-- =========================================================================

CREATE TABLE IF NOT EXISTS locations (
    name TEXT PRIMARY KEY
        CHECK (length(trim(name)) > 0 AND name = trim(name)),
    lat  REAL NOT NULL
        CHECK (lat BETWEEN -90.0 AND 90.0),
    lon  REAL NOT NULL
        CHECK (lon BETWEEN -180.0 AND 180.0)
) STRICT;

CREATE TABLE IF NOT EXISTS users (
    user_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    cnic       TEXT    NOT NULL UNIQUE
        CHECK (
            length(cnic) = 15
            AND cnic GLOB '[1-9][0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9][0-9][0-9][0-9]-[0-9]'
        ),
    name       TEXT    NOT NULL
        CHECK (length(trim(name)) BETWEEN 2 AND 100 AND name = trim(name)),
    phone      TEXT    NOT NULL -- CHANGED: not UNIQUE any more, a family can share one number
        CHECK (
            length(phone) = 11
            AND phone GLOB '03[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]'
        ),
    created_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        CHECK (
            length(created_at) = 20
            AND created_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]Z'
        ),
    updated_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        CHECK (
            length(updated_at) = 20
            AND updated_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]Z'
        )
) STRICT;

CREATE TABLE IF NOT EXISTS driver_profiles (
    user_id       INTEGER PRIMARY KEY,
    license_no    TEXT    NOT NULL UNIQUE
        CHECK (length(trim(license_no)) BETWEEN 4 AND 30 AND license_no = trim(license_no)),
    vehicle       TEXT    NOT NULL
        CHECK (length(trim(vehicle)) BETWEEN 2 AND 80 AND vehicle = trim(vehicle)),
    license_plate TEXT    NOT NULL UNIQUE
        CHECK (
            length(trim(license_plate)) BETWEEN 3 AND 20
            AND license_plate = upper(trim(license_plate))
        ),
    capacity      INTEGER NOT NULL
        CHECK (capacity BETWEEN 1 AND 20),
    created_at    TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        CHECK (
            length(created_at) = 20
            AND created_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]Z'
        ),
    updated_at    TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        CHECK (
            length(updated_at) = 20
            AND updated_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]Z'
        ),
    FOREIGN KEY (user_id) REFERENCES users(user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE
) STRICT;

CREATE TABLE IF NOT EXISTS rides (
    ride_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    driver_id       INTEGER NOT NULL,
    start_node      TEXT    NOT NULL,
    end_node        TEXT    NOT NULL,
    total_dist_km   REAL    NOT NULL
        CHECK (total_dist_km > 0.0 AND total_dist_km <= 5000.0),
    seats_offered   INTEGER NOT NULL
        CHECK (seats_offered BETWEEN 1 AND 20),
    seats_available INTEGER NOT NULL
        CHECK (seats_available >= 0 AND seats_available <= seats_offered),
    status          TEXT    NOT NULL DEFAULT 'OPEN'
        CHECK (status IN ('OPEN', 'CLOSED', 'IN_PROGRESS', 'COMPLETED')),
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        CHECK (
            length(created_at) = 20
            AND created_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]Z'
        ),
    updated_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        CHECK (
            length(updated_at) = 20
            AND updated_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]Z'
        ),
    CHECK (start_node != end_node),
    CHECK (seats_available > 0 OR status != 'OPEN'),
    FOREIGN KEY (driver_id)  REFERENCES driver_profiles(user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (start_node) REFERENCES locations(name)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (end_node)   REFERENCES locations(name)
        ON DELETE RESTRICT ON UPDATE CASCADE
) STRICT;

CREATE TABLE IF NOT EXISTS ride_stops (
    ride_id    INTEGER NOT NULL,
    stop_order INTEGER NOT NULL CHECK (stop_order >= 0),
    location   TEXT    NOT NULL,
    PRIMARY KEY (ride_id, stop_order),
    UNIQUE (ride_id, location),
    FOREIGN KEY (ride_id)  REFERENCES rides(ride_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (location) REFERENCES locations(name)
        ON DELETE RESTRICT ON UPDATE CASCADE
) STRICT;

CREATE TABLE IF NOT EXISTS ride_requests (
    request_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    ride_id      INTEGER NOT NULL,
    rider_id     INTEGER NOT NULL,
    pickup       TEXT    NOT NULL,
    dropoff      TEXT    NOT NULL,
    seats_needed INTEGER NOT NULL CHECK (seats_needed BETWEEN 1 AND 20),
    fare         REAL    NOT NULL DEFAULT 0.0
        CHECK (fare >= 0.0 AND fare <= 1000000.0),
    status       TEXT    NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'ACCEPTED', 'NOT_ACCEPTED', 'REJECTED', 'CANCELLED')),
    created_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        CHECK (
            length(created_at) = 20
            AND created_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]Z'
        ),
    updated_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        CHECK (
            length(updated_at) = 20
            AND updated_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]Z'
        ),
    CHECK (pickup != dropoff),
    FOREIGN KEY (ride_id)  REFERENCES rides(ride_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (rider_id) REFERENCES users(user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (pickup)   REFERENCES locations(name)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (dropoff)  REFERENCES locations(name)
        ON DELETE RESTRICT ON UPDATE CASCADE
) STRICT;

-- =========================================================================
-- 2. INDEXES (FK lookup performance + active duplicate-request prevention)
-- =========================================================================

CREATE INDEX IF NOT EXISTS idx_rides_driver_id
    ON rides(driver_id);

CREATE INDEX IF NOT EXISTS idx_rides_status
    ON rides(status);

CREATE INDEX IF NOT EXISTS idx_rides_start_end
    ON rides(start_node, end_node);

CREATE INDEX IF NOT EXISTS idx_ride_stops_location
    ON ride_stops(location);

CREATE INDEX IF NOT EXISTS idx_ride_requests_ride_status
    ON ride_requests(ride_id, status);

CREATE INDEX IF NOT EXISTS idx_ride_requests_rider_id
    ON ride_requests(rider_id);

-- Prevents a rider from having multiple PENDING/ACCEPTED requests on the same ride,
-- while still allowing re-requesting if a prior request was REJECTED or NOT_ACCEPTED.
CREATE UNIQUE INDEX IF NOT EXISTS ux_ride_requests_active_rider
    ON ride_requests(ride_id, rider_id)
    WHERE status IN ('PENDING', 'ACCEPTED');

-- =========================================================================
-- 3. TRIGGERS (Cross-table invariants, state machines, cascading updates)
-- =========================================================================

-- Timestamp maintenance triggers (column-scoped so they never recurse, even
-- when updates occur within the same second with recursive_triggers = ON)
CREATE TRIGGER IF NOT EXISTS trg_users_updated_at
AFTER UPDATE OF cnic, name, phone ON users
BEGIN
    UPDATE users
       SET updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
     WHERE user_id = NEW.user_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_driver_profiles_updated_at
AFTER UPDATE OF license_no, vehicle, license_plate, capacity ON driver_profiles
BEGIN
    UPDATE driver_profiles
       SET updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
     WHERE user_id = NEW.user_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_rides_updated_at
AFTER UPDATE OF driver_id, start_node, end_node, total_dist_km, seats_offered, seats_available, status ON rides
BEGIN
    UPDATE rides
       SET updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
     WHERE ride_id = NEW.ride_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_ride_requests_updated_at
AFTER UPDATE OF ride_id, rider_id, pickup, dropoff, seats_needed, fare, status ON ride_requests
BEGIN
    UPDATE ride_requests
       SET updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
     WHERE request_id = NEW.request_id;
END;

-- Prevent shrinking a driver's vehicle capacity below any OPEN ride's seats_offered
CREATE TRIGGER IF NOT EXISTS trg_driver_profiles_capacity_upd
BEFORE UPDATE OF capacity ON driver_profiles
BEGIN
    SELECT RAISE(ABORT, 'capacity cannot be reduced below seats_offered on an OPEN ride')
    WHERE EXISTS (
        SELECT 1
          FROM rides
         WHERE driver_id = NEW.user_id
           AND status = 'OPEN'
           AND seats_offered > NEW.capacity
    );
END;

-- Enforce ride creation invariants (initial seats = seats_offered, status = OPEN, <= capacity)
CREATE TRIGGER IF NOT EXISTS trg_rides_before_insert
BEFORE INSERT ON rides
BEGIN
    SELECT RAISE(ABORT, 'New rides must start with status OPEN')
    WHERE NEW.status != 'OPEN';

    SELECT RAISE(ABORT, 'New rides must start with seats_available equal to seats_offered')
    WHERE NEW.seats_available != NEW.seats_offered;

    SELECT RAISE(ABORT, 'seats_offered exceeds driver vehicle capacity')
    WHERE NEW.seats_offered > (
        SELECT capacity
          FROM driver_profiles
         WHERE user_id = NEW.driver_id
    );
END;

-- Protect immutable ride fields and keep OPEN/CLOSED + seat math strictly consistent
CREATE TRIGGER IF NOT EXISTS trg_rides_before_update
BEFORE UPDATE OF driver_id, start_node, end_node, seats_offered, seats_available, status ON rides
BEGIN
    SELECT RAISE(ABORT, 'Cannot change driver_id, start_node, or end_node after ride creation')
    WHERE NEW.driver_id != OLD.driver_id
       OR NEW.start_node != OLD.start_node
       OR NEW.end_node != OLD.end_node;

    SELECT RAISE(ABORT, 'Illegal ride status change')
    WHERE NEW.status != OLD.status
    AND NOT (
          (OLD.status = 'OPEN' AND NEW.status IN ('CLOSED', 'IN_PROGRESS'))
          OR (OLD.status = 'CLOSED' AND OLD.seats_available = 0
              AND NEW.status IN ('OPEN', 'IN_PROGRESS'))
          OR (OLD.status = 'IN_PROGRESS' AND NEW.status = 'COMPLETED')
    );
    
    SELECT RAISE(ABORT, 'seats_offered exceeds driver vehicle capacity')
    WHERE NEW.seats_offered > (
        SELECT capacity
          FROM driver_profiles
         WHERE user_id = NEW.driver_id
    );

    SELECT RAISE(ABORT, 'seats_offered cannot be less than already accepted seats')
    WHERE NEW.seats_offered < COALESCE(
        (SELECT SUM(seats_needed)
           FROM ride_requests
          WHERE ride_id = NEW.ride_id
            AND status = 'ACCEPTED'),
        0
    );

    SELECT RAISE(ABORT, 'seats_available must equal seats_offered minus accepted seats')
    WHERE NEW.seats_available != (
        NEW.seats_offered - COALESCE(
            (SELECT SUM(seats_needed)
               FROM ride_requests
              WHERE ride_id = NEW.ride_id
                AND status = 'ACCEPTED'),
            0
        )
    );
END;

-- When a ride transitions OPEN -> CLOSED, any remaining PENDING requests become NOT_ACCEPTED
CREATE TRIGGER IF NOT EXISTS trg_rides_after_close
AFTER UPDATE OF status ON rides
WHEN OLD.status = 'OPEN' AND NEW.status != 'OPEN'
BEGIN
    UPDATE ride_requests
       SET status = 'NOT_ACCEPTED',
           updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
     WHERE ride_id = NEW.ride_id
       AND status = 'PENDING';
END;

-- Enforce ride_request creation rules
CREATE TRIGGER IF NOT EXISTS trg_ride_requests_before_insert
BEFORE INSERT ON ride_requests
BEGIN
    SELECT RAISE(ABORT, 'New ride requests must start with status PENDING')
    WHERE NEW.status != 'PENDING';

    SELECT RAISE(ABORT, 'Driver cannot request a seat on their own ride')
    WHERE NEW.rider_id = (
        SELECT driver_id FROM rides WHERE ride_id = NEW.ride_id
    );

    SELECT RAISE(ABORT, 'Cannot request a CLOSED ride')
    WHERE (SELECT status FROM rides WHERE ride_id = NEW.ride_id) != 'OPEN';

    SELECT RAISE(ABORT, 'Not enough seats available on this ride')
    WHERE NEW.seats_needed > (
        SELECT seats_available FROM rides WHERE ride_id = NEW.ride_id
    );
END;

-- Enforce ride_request immutability and legal status transitions
CREATE TRIGGER IF NOT EXISTS trg_ride_requests_before_update
BEFORE UPDATE OF ride_id, rider_id, seats_needed, pickup, dropoff, status ON ride_requests
BEGIN
    SELECT RAISE(ABORT, 'Cannot modify ride_id, rider_id, seats_needed, pickup, or dropoff on an existing request')
    WHERE NEW.ride_id != OLD.ride_id
       OR NEW.rider_id != OLD.rider_id
       OR NEW.seats_needed != OLD.seats_needed
       OR NEW.pickup != OLD.pickup
       OR NEW.dropoff != OLD.dropoff;

    SELECT RAISE(ABORT, 'Cannot change status of a finalized request')
    WHERE OLD.status != 'PENDING' AND NEW.status != OLD.status
    AND NOT (OLD.status = 'ACCEPTED' AND NEW.status = 'CANCELLED');

    SELECT RAISE(ABORT, 'Cannot cancel after the ride has started')
    WHERE NEW.status = 'CANCELLED'
      AND (SELECT status FROM rides WHERE ride_id = NEW.ride_id) IN ('IN_PROGRESS', 'COMPLETED');

    SELECT RAISE(ABORT, 'Cannot accept request on a CLOSED ride')
    WHERE OLD.status = 'PENDING'
      AND NEW.status = 'ACCEPTED'
      AND (SELECT status FROM rides WHERE ride_id = NEW.ride_id) != 'OPEN';

    SELECT RAISE(ABORT, 'Not enough seats remaining to accept this request')
    WHERE OLD.status = 'PENDING'
      AND NEW.status = 'ACCEPTED'
      AND NEW.seats_needed > (SELECT seats_available FROM rides WHERE ride_id = NEW.ride_id);
END;

-- When a request becomes ACCEPTED:
-- 1) Recompute rides.seats_available from authoritative accepted sum
-- 2) Automatically CLOSE the ride if seats_available reaches 0
-- 3) Mark other PENDING requests that can no longer fit as NOT_ACCEPTED
CREATE TRIGGER IF NOT EXISTS trg_ride_requests_after_accept
AFTER UPDATE OF status ON ride_requests
WHEN OLD.status = 'PENDING' AND NEW.status = 'ACCEPTED'
BEGIN
    UPDATE rides
       SET seats_available = seats_offered - (
               SELECT COALESCE(SUM(seats_needed), 0)
                 FROM ride_requests
                WHERE ride_id = NEW.ride_id
                  AND status = 'ACCEPTED'
           ),
           status = CASE
               WHEN (seats_offered - (
                   SELECT COALESCE(SUM(seats_needed), 0)
                     FROM ride_requests
                    WHERE ride_id = NEW.ride_id
                      AND status = 'ACCEPTED'
               )) = 0 THEN 'CLOSED'
               ELSE status
           END,
           updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
     WHERE ride_id = NEW.ride_id;

    UPDATE ride_requests
       SET status = 'NOT_ACCEPTED',
           updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
     WHERE ride_id = NEW.ride_id
       AND status = 'PENDING'
       AND seats_needed > (SELECT seats_available FROM rides WHERE ride_id = NEW.ride_id);
END;
CREATE TRIGGER IF NOT EXISTS trg_ride_requests_after_cancel
AFTER UPDATE OF status ON ride_requests
WHEN OLD.status = 'ACCEPTED' AND NEW.status = 'CANCELLED'
BEGIN
    UPDATE rides
       SET seats_available = seats_available + NEW.seats_needed,
           status = CASE
                              WHEN status = 'CLOSED' AND seats_available = 0 THEN 'OPEN'
               ELSE status
           END
     WHERE ride_id = NEW.ride_id;
END;
-- =========================================================================
-- 4. VIEWS (Clean read models for FastAPI / reporting / debugging)
-- =========================================================================

CREATE VIEW IF NOT EXISTS v_users_with_profiles AS
SELECT
    u.user_id,
    u.cnic,
    u.name,
    u.phone,
    u.created_at,
    dp.license_no,
    dp.vehicle,
    dp.license_plate,
    dp.capacity,
    CASE WHEN dp.user_id IS NOT NULL THEN 1 ELSE 0 END AS is_driver
FROM users u
LEFT JOIN driver_profiles dp ON dp.user_id = u.user_id;

CREATE VIEW IF NOT EXISTS v_open_rides AS
SELECT
    r.ride_id,
    r.driver_id,
    u.name AS driver_name,
    u.phone AS driver_phone,
    dp.vehicle,
    dp.license_plate,
    dp.capacity AS vehicle_capacity,
    r.start_node,
    r.end_node,
    r.total_dist_km,
    r.seats_offered,
    r.seats_available,
    (r.seats_offered - r.seats_available) AS booked_seats,
    r.status,
    r.created_at
FROM rides r
JOIN driver_profiles dp ON dp.user_id = r.driver_id
JOIN users u ON u.user_id = dp.user_id
WHERE r.status = 'OPEN';

CREATE VIEW IF NOT EXISTS v_ride_requests_detailed AS
SELECT
    rr.request_id,
    rr.ride_id,
    rr.rider_id,
    ru.name AS rider_name,
    ru.phone AS rider_phone,
    r.driver_id,
    du.name AS driver_name,
    rr.pickup,
    rr.dropoff,
    rr.seats_needed,
    rr.fare,
    rr.status AS request_status,
    r.status AS ride_status,
    r.seats_available AS ride_seats_available,
    rr.created_at,
    rr.updated_at
FROM ride_requests rr
JOIN users ru ON ru.user_id = rr.rider_id
JOIN rides r ON r.ride_id = rr.ride_id
JOIN users du ON du.user_id = r.driver_id;
"""


# =========================================================================
# Normalization & Format Validation Helpers
# =========================================================================

def normalize_cnic(cnic: str) -> str:
    """Validate and normalize a Pakistani CNIC to canonical 'XXXXX-XXXXXXX-X'."""
    if not isinstance(cnic, str):
        raise ValueError("CNIC must be a string.")
    compact = re.sub(r"[\s-]+", "", cnic.strip())
    if len(compact) != 13 or not (compact.isascii() and compact.isdigit()):
        raise ValueError("CNIC must contain exactly 13 digits (XXXXX-XXXXXXX-X).")
    formatted = f"{compact[:5]}-{compact[5:12]}-{compact[12]}"
    if not CNIC_RE.match(formatted):
        raise ValueError("Invalid Pakistani CNIC format (first digit must be 1-9).")
    return formatted


def normalize_phone(phone: str) -> str:
    """Validate and normalize a Pakistani mobile number to canonical '03XXXXXXXXX'."""
    if not isinstance(phone, str):
        raise ValueError("Phone number must be a string.")
    compact = re.sub(r"[\s-]+", "", phone.strip())
    if PHONE_LOCAL_RE.match(compact):
        return compact
    intl_match = PHONE_INTL_RE.match(compact)
    if intl_match:
        return "0" + intl_match.group(1)
    raise ValueError(
        "Invalid Pakistani mobile number. Use 03XXXXXXXXX, 03XX-XXXXXXX, or +923XXXXXXXXX."
    )


def normalize_plate(license_plate: str) -> str:
    """Normalize a vehicle license plate to trimmed uppercase."""
    if not isinstance(license_plate, str):
        raise ValueError("License plate must be a string.")
    plate = re.sub(r"\s+", " ", license_plate.strip().upper())
    if not (3 <= len(plate) <= 20):
        raise ValueError("License plate length must be between 3 and 20 characters.")
    return plate


def _extract_stop_names(stops: Sequence[str | dict]) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for stop in stops:
        name = stop["name"] if isinstance(stop, dict) else str(stop)
        name = name.strip()
        if not name:
            raise ValueError("Stop name cannot be empty.")
        if name in seen:
            raise ValueError(f"Duplicate stop '{name}' in route.")
        seen.add(name)
        names.append(name)
    if len(names) < 2:
        raise ValueError("A ride route must contain at least 2 distinct stops.")
    return names


# =========================================================================
# Database Manager (Transactional "Stored-Procedure" Equivalents)
# =========================================================================

class SmartRideDatabase:
    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        # isolation_level=None disables implicit Python transactions so
        # transaction() has full control over BEGIN IMMEDIATE / COMMIT / ROLLBACK.
        self.conn = sqlite3.connect(
            self.db_path,
            isolation_level=None,
            check_same_thread=False,
        )
        self.conn.row_factory = sqlite3.Row
        self._configure_connection()

    def _configure_connection(self) -> None:
        cur = self.conn.cursor()
        cur.execute("PRAGMA foreign_keys = ON;")
        cur.execute("PRAGMA recursive_triggers = OFF;")
        cur.execute("PRAGMA busy_timeout = 5000;")
        if self.db_path != ":memory:":
            cur.execute("PRAGMA journal_mode = WAL;")
            cur.execute("PRAGMA synchronous = NORMAL;")
        cur.close()

    def close(self) -> None:
        with self._lock:
            self.conn.close()

    def __enter__(self) -> SmartRideDatabase:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Cursor]:
        """Atomic write transaction (supports nested calls safely via SAVEPOINT)."""
        with self._lock:
            cur = self.conn.cursor()
            nested = self.conn.in_transaction
            sp_name = "sp_smartride"
            if nested:
                cur.execute(f"SAVEPOINT {sp_name};")
            else:
                cur.execute("BEGIN IMMEDIATE;")
            try:
                yield cur
                if nested:
                    cur.execute(f"RELEASE SAVEPOINT {sp_name};")
                else:
                    cur.execute("COMMIT;")
            except BaseException:
                if nested:
                    cur.execute(f"ROLLBACK TO SAVEPOINT {sp_name};")
                    cur.execute(f"RELEASE SAVEPOINT {sp_name};")
                else:
                    cur.execute("ROLLBACK;")
                raise
            finally:
                cur.close()

    # --- Initialization & Diagnostics ---

    def init_db(self, locations: dict[str, tuple[float, float]] | None = None) -> None:
        """Create schema (tables, indexes, triggers, views) and seed Lahore locations."""
        with self._lock:
            self.conn.executescript(SCHEMA_SQL)
            self.conn.execute("PRAGMA foreign_keys = ON;")
        self.seed_locations(NODES if locations is None else locations)

    def seed_locations(self, locations: dict[str, tuple[float, float]]) -> None:
        """Upsert valid map locations from data.map_data.NODES."""
        with self.transaction() as cur:
            cur.executemany(
                """
                INSERT INTO locations (name, lat, lon)
                VALUES (?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    lat = excluded.lat,
                    lon = excluded.lon
                """,
                [(name.strip(), float(lat), float(lon)) for name, (lat, lon) in locations.items()],
            )

    def check_integrity(self) -> dict[str, list]:
        """Run SQLite structural and foreign-key integrity audits."""
        with self._lock:
            integrity = [r[0] for r in self.conn.execute("PRAGMA integrity_check;").fetchall()]
            fk_issues = [dict(r) for r in self.conn.execute("PRAGMA foreign_key_check;").fetchall()]
        return {"integrity_check": integrity, "foreign_key_issues": fk_issues}

    # --- Transactional Write Operations ("Stored Procedures") ---

    def register_user(self, cnic: str, name: str, phone: str) -> int:
        clean_cnic = normalize_cnic(cnic)
        clean_phone = normalize_phone(phone)
        clean_name = name.strip()
        if not (2 <= len(clean_name) <= 100):
            raise ValueError("Name length must be between 2 and 100 characters.")

        with self.transaction() as cur:
            cur.execute(
                "INSERT INTO users (cnic, name, phone) VALUES (?, ?, ?);",
                (clean_cnic, clean_name, clean_phone),
            )
            rowid = cur.lastrowid
            if rowid is None:
                raise RuntimeError("Failed to retrieve lastrowid after inserting user.")
            return int(rowid)

    def register_driver(
        self,
        user_id: int,
        license_no: str,
        vehicle: str,
        license_plate: str,
        capacity: int,
    ) -> None:
        clean_license = license_no.strip()
        clean_vehicle = vehicle.strip()
        clean_plate = normalize_plate(license_plate)

        with self.transaction() as cur:
            cur.execute(
                """
                INSERT INTO driver_profiles (user_id, license_no, vehicle, license_plate, capacity)
                VALUES (?, ?, ?, ?, ?);
                """,
                (user_id, clean_license, clean_vehicle, clean_plate, capacity),
            )

    def create_ride(
        self,
        driver_id: int,
        start_node: str,
        end_node: str,
        total_dist_km: float,
        seats_offered: int,
        stops: Sequence[str | dict],
    ) -> int:
        stop_names = _extract_stop_names(stops)
        start_clean = start_node.strip()
        end_clean = end_node.strip()

        if stop_names[0] != start_clean or stop_names[-1] != end_clean:
            raise ValueError("stops must begin with start_node and end with end_node.")

        with self.transaction() as cur:
            cur.execute(
                """
                INSERT INTO rides (
                    driver_id, start_node, end_node, total_dist_km,
                    seats_offered, seats_available, status
                )
                VALUES (?, ?, ?, ?, ?, ?, 'OPEN');
                """,
                (driver_id, start_clean, end_clean, float(total_dist_km), seats_offered, seats_offered),
            )
            ride_id_raw = cur.lastrowid
            if ride_id_raw is None:
                raise RuntimeError("Failed to retrieve lastrowid after inserting ride.")
            ride_id = int(ride_id_raw)
            cur.executemany(
                "INSERT INTO ride_stops (ride_id, stop_order, location) VALUES (?, ?, ?);",
                [(ride_id, idx, loc) for idx, loc in enumerate(stop_names)],
            )
            return ride_id

    def update_ride_stops(self, ride_id: int, stops: Sequence[str | dict]) -> None:
        stop_names = _extract_stop_names(stops)
        with self.transaction() as cur:
            row = cur.execute(
                "SELECT start_node, end_node, status FROM rides WHERE ride_id = ?;",
                (ride_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"Ride {ride_id} not found.")
            if stop_names[0] != row["start_node"] or stop_names[-1] != row["end_node"]:
                raise ValueError("Updated stops must begin with start_node and end with end_node.")

            cur.execute("DELETE FROM ride_stops WHERE ride_id = ?;", (ride_id,))
            cur.executemany(
                "INSERT INTO ride_stops (ride_id, stop_order, location) VALUES (?, ?, ?);",
                [(ride_id, idx, loc) for idx, loc in enumerate(stop_names)],
            )

    def request_ride(
        self,
        ride_id: int,
        rider_id: int,
        pickup: str,
        dropoff: str,
        seats_needed: int = 1,
        fare: float = 0.0,
    ) -> int:
        with self.transaction() as cur:
            cur.execute(
                """
                INSERT INTO ride_requests (
                    ride_id, rider_id, pickup, dropoff, seats_needed, fare, status
                )
                VALUES (?, ?, ?, ?, ?, ?, 'PENDING');
                """,
                (ride_id, rider_id, pickup.strip(), dropoff.strip(), seats_needed, float(fare)),
            )
            request_id = cur.lastrowid
            if request_id is None:
                raise RuntimeError("Failed to retrieve lastrowid after inserting ride request.")
            return int(request_id)
        
    def accept_request(
        self,
        ride_id: int,
        request_id: int,
        updated_stops: Sequence[str | dict] | None = None,
    ) -> dict:
        """
        Atomically accept a PENDING request on a ride.

        Database triggers automatically:
        - verify the ride is OPEN and has enough seats,
        - deduct rides.seats_available from the authoritative ACCEPTED sum,
        - transition rides.status to 'CLOSED' if seats_available reaches 0,
        - mark any other PENDING requests that can no longer fit as 'NOT_ACCEPTED'.

        Returns a summary dict so RideManager can sync its in-memory structures.
        """
        with self.transaction() as cur:
            before_pending = {
                r["request_id"]
                for r in cur.execute(
                    "SELECT request_id FROM ride_requests WHERE ride_id = ? AND status = 'PENDING';",
                    (ride_id,),
                ).fetchall()
            }

            if request_id not in before_pending:
                raise ValueError(f"Pending request {request_id} not found on ride {ride_id}.")

            # Replace route stops before flipping status (so detour persistence and
            # acceptance succeed or roll back as a single atomic unit).
            if updated_stops is not None:
                stop_names = _extract_stop_names(updated_stops)
                ride_endpoints = cur.execute(
                    "SELECT start_node, end_node FROM rides WHERE ride_id = ?;",
                    (ride_id,),
                ).fetchone()
                if stop_names[0] != ride_endpoints["start_node"] or stop_names[-1] != ride_endpoints["end_node"]:
                    raise ValueError("Updated stops must begin with start_node and end with end_node.")
                cur.execute("DELETE FROM ride_stops WHERE ride_id = ?;", (ride_id,))
                cur.executemany(
                    "INSERT INTO ride_stops (ride_id, stop_order, location) VALUES (?, ?, ?);",
                    [(ride_id, idx, loc) for idx, loc in enumerate(stop_names)],
                )

            cur.execute(
                """
                UPDATE ride_requests
                   SET status = 'ACCEPTED'
                 WHERE request_id = ? AND ride_id = ? AND status = 'PENDING';
                """,
                (request_id, ride_id),
            )
            if cur.rowcount != 1:
                raise ValueError(f"Could not accept request {request_id} on ride {ride_id}.")

            ride_row = cur.execute(
                "SELECT seats_available, status FROM rides WHERE ride_id = ?;",
                (ride_id,),
            ).fetchone()

            not_accepted_ids = [
                r["request_id"]
                for r in cur.execute(
                    """
                    SELECT request_id
                      FROM ride_requests
                     WHERE ride_id = ? AND status = 'NOT_ACCEPTED';
                    """,
                    (ride_id,),
                ).fetchall()
                if r["request_id"] in before_pending
            ]

            return {
                "ride_id": ride_id,
                "accepted_request_id": request_id,
                "seats_available": ride_row["seats_available"],
                "ride_status": ride_row["status"],
                "not_accepted_request_ids": not_accepted_ids,
            }
    
    def update_request_fares(self, fares: dict[int, float]) -> None:
        with self.transaction() as cur:
            cur.executemany(
                "UPDATE ride_requests SET fare = ? WHERE request_id = ?;",
                [(fare, request_id) for request_id, fare in fares.items()],
            )
    
    def reject_request(self, ride_id: int, request_id: int) -> None:
        """Explicitly reject a PENDING request (sets status = 'REJECTED')."""
        with self.transaction() as cur:
            cur.execute(
                """
                UPDATE ride_requests
                   SET status = 'REJECTED'
                 WHERE request_id = ? AND ride_id = ? AND status = 'PENDING';
                """,
                (request_id, ride_id),
            )
            if cur.rowcount != 1:
                raise ValueError(f"Pending request {request_id} not found on ride {ride_id}.")

    def close_ride(self, ride_id: int, driver_id: int | None = None) -> list[int]:
        """
        Close an OPEN ride (driver cancellation or completion).
        Trigger trg_rides_after_close automatically marks remaining PENDING
        requests as 'NOT_ACCEPTED'. Returns those request IDs.
        """
        with self.transaction() as cur:
            row = cur.execute(
                "SELECT driver_id, status FROM rides WHERE ride_id = ?;",
                (ride_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"Ride {ride_id} not found.")
            if driver_id is not None and row["driver_id"] != driver_id:
                raise ValueError(f"User {driver_id} is not the driver of ride {ride_id}.")
            if row["status"] != "OPEN":
                raise ValueError(f"Ride {ride_id} is already CLOSED.")

            pending_ids = [
                r["request_id"]
                for r in cur.execute(
                    "SELECT request_id FROM ride_requests WHERE ride_id = ? AND status = 'PENDING';",
                    (ride_id,),
                ).fetchall()
            ]

            cur.execute("UPDATE rides SET status = 'CLOSED' WHERE ride_id = ?;", (ride_id,))
            return pending_ids

    def start_ride(self, ride_id: int) -> None:
        with self.transaction() as cur:
            row = cur.execute(
                "SELECT COUNT(*) AS total FROM ride_requests WHERE ride_id = ? AND status = 'ACCEPTED';",
                (ride_id,),
            ).fetchone()
            if row["total"] == 0:
                raise ValueError("At least one passenger is needed to start.")
            cur.execute(
                "UPDATE rides SET status = 'IN_PROGRESS' WHERE ride_id = ? AND status IN ('OPEN', 'CLOSED');",
                (ride_id,),
            )
            if cur.rowcount != 1:
                raise ValueError(f"Ride {ride_id} is not available to start.")

    def complete_ride(self, ride_id: int) -> None:
        with self.transaction() as cur:
            cur.execute(
                "UPDATE rides SET status = 'COMPLETED' WHERE ride_id = ? AND status = 'IN_PROGRESS';",
                (ride_id,),
            )
            if cur.rowcount != 1:
                raise ValueError(f"Ride {ride_id} is not in progress.")

    def cancel_request(self, ride_id: int, request_id: int) -> None:
        with self.transaction() as cur:
            cur.execute(
                """
                UPDATE ride_requests
                   SET status = 'CANCELLED', fare = 0.0
                 WHERE request_id = ? AND ride_id = ? AND status IN ('PENDING', 'ACCEPTED');
                """,
                (request_id, ride_id),
            )
            if cur.rowcount != 1:
                raise ValueError(f"Active request {request_id} not found on ride {ride_id}.")

    # --- Queries ---

    def get_ride_stops(self, ride_id: int) -> list[dict]:
        with self._lock:
            rows = self.conn.execute(
                """
                SELECT l.name, l.lat, l.lon
                  FROM ride_stops rs
                  JOIN locations l ON l.name = rs.location
                 WHERE rs.ride_id = ?
                 ORDER BY rs.stop_order ASC;
                """,
                (ride_id,),
            ).fetchall()
        return [{"name": r["name"], "lat": r["lat"], "lon": r["lon"]} for r in rows]

    def get_open_rides(self) -> list[dict]:
        with self._lock:
            rows = self.conn.execute("SELECT * FROM v_open_rides ORDER BY ride_id ASC;").fetchall()
        return [dict(r) for r in rows]

    def get_requests_for_ride(self, ride_id: int, status: str | None = None) -> list[dict]:
        with self._lock:
            if status is not None:
                rows = self.conn.execute(
                    """
                    SELECT * FROM v_ride_requests_detailed
                     WHERE ride_id = ? AND request_status = ?
                     ORDER BY request_id ASC;
                    """,
                    (ride_id, status),
                ).fetchall()
            else:
                rows = self.conn.execute(
                    """
                    SELECT * FROM v_ride_requests_detailed
                     WHERE ride_id = ?
                     ORDER BY request_id ASC;
                    """,
                    (ride_id,),
                ).fetchall()
        return [dict(r) for r in rows]

    def get_requests_for_rider(self, rider_id: int) -> list[dict]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM v_ride_requests_detailed WHERE rider_id = ? ORDER BY request_id DESC;",
                (rider_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    # --- Startup Hydration into In-Memory DSA Structures ---

    def hydrate_managers(self, user_manager, ride_manager) -> None:
        """
        Rebuild UserManager.users (HashMap) and RideManager.rides (HashMap)
        along with each Ride's DoublyLinkedList route, LinkedList request_list,
        and passengers list directly from SQLite — without re-running Dijkstra.
        """
        from ds.linkedlist import LinkedList

        with self._lock:
            # 1. Hydrate Users + DriverProfiles
            user_rows = self.conn.execute(
                "SELECT * FROM v_users_with_profiles ORDER BY user_id ASC;"
            ).fetchall()
            max_user_id = 0
            for r in user_rows:
                user = User(r["user_id"], r["cnic"], r["name"], r["phone"])
                if r["is_driver"]:
                    user.set_driver_profile(
                        DriverProfile(
                            r["license_no"],
                            r["vehicle"],
                            r["license_plate"],
                            r["capacity"],
                        )
                    )
                user_manager.users.insert(user.user_id, user)
                if user.user_id > max_user_id:
                    max_user_id = user.user_id

            has_seq = self.conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sqlite_sequence';"
            ).fetchone()
            seq_map = (
                {
                    r["name"]: r["seq"]
                    for r in self.conn.execute("SELECT name, seq FROM sqlite_sequence;").fetchall()
                }
                if has_seq
                else {}
            )
            user_manager._next_user_id = max(max_user_id, seq_map.get("users", 0)) + 1

            # 2. Hydrate Rides + DoublyLinkedList stops
            ride_rows = self.conn.execute("SELECT * FROM rides ORDER BY ride_id ASC;").fetchall()
            max_ride_id = 0
            for r in ride_rows:
                driver = user_manager.get_user(r["driver_id"])
                if driver is None:
                    continue
                route_dll = DoublyLinkedList()
                for stop in self.get_ride_stops(r["ride_id"]):
                    route_dll.insertAtEnd(stop)

                ride = object.__new__(Ride)
                ride.ride_id = r["ride_id"]
                ride.driver = driver
                ride.start = r["start_node"]
                ride.end = r["end_node"]
                ride.total_dist_km = r["total_dist_km"]
                ride.route = route_dll
                ride.seats_available = r["seats_available"]
                ride.request_list = LinkedList()
                ride.passengers = []
                ride.status = r["status"]

                ride_manager.rides.insert(ride.ride_id, ride)
                if ride.ride_id > max_ride_id:
                    max_ride_id = ride.ride_id
            ride_manager._next_ride_id = max(max_ride_id, seq_map.get("rides", 0)) + 1

            # 3. Hydrate RideRequests (PENDING -> request_list, ACCEPTED -> passengers)
            req_rows = self.conn.execute(
                "SELECT * FROM ride_requests ORDER BY request_id ASC;"
            ).fetchall()
            max_req_id = 0
            for r in req_rows:
                if r["request_id"] > max_req_id:
                    max_req_id = r["request_id"]
                ride = ride_manager._get_ride(r["ride_id"])
                rider = user_manager.get_user(r["rider_id"])
                if ride is None or rider is None:
                    continue

                req = RideRequest(
                    request_id=r["request_id"],
                    rider=rider,
                    pickup=r["pickup"],
                    dropoff=r["dropoff"],
                    ride_id=r["ride_id"],
                    seats_needed=r["seats_needed"],
                    fare=r["fare"],
                    status=r["status"],
                )
                if r["status"] == "PENDING":
                    ride.request_list.insert_at_end(req)
                elif r["status"] == "ACCEPTED":
                    ride.passengers.append(req)

            ride_manager._next_request_id = max(max_req_id, seq_map.get("ride_requests", 0)) + 1

    # =====================================================================
    # NEW FUNCTIONS (added for the mobile app)
    # =====================================================================

    def init_mobile_tables(self) -> None:
        """Create the login table and the one-active-ride rule (SQL is at the end of this file)."""
        with self._lock:
            self.conn.executescript(MOBILE_SQL)

    def save_password(self, user_id: int, password_hash: str) -> None:
        with self.transaction() as cur:
            cur.execute(
                "INSERT INTO accounts (user_id, password_hash) VALUES (?, ?);",
                (user_id, password_hash),
            )

    def get_account(self, cnic: str) -> dict | None:
        with self._lock:
            row = self.conn.execute(
                """
                SELECT a.user_id, a.password_hash
                  FROM accounts a
                  JOIN users u ON u.user_id = a.user_id
                 WHERE u.cnic = ?;
                """,
                (cnic,),
            ).fetchone()
        return None if row is None else dict(row)

    def get_rides_for_driver(self, driver_id: int) -> list[dict]:
        """Every ride this driver posted, with the number of passengers and total fare."""
        with self._lock:
            rows = self.conn.execute(
                """
                SELECT r.ride_id, r.start_node, r.end_node, r.status, r.seats_available, r.created_at,
                       COUNT(rr.request_id) AS passengers,
                       COALESCE(SUM(rr.fare), 0.0) AS total_fare
                  FROM rides r
                  LEFT JOIN ride_requests rr
                    ON rr.ride_id = r.ride_id AND rr.status = 'ACCEPTED'
                 WHERE r.driver_id = ?
                 GROUP BY r.ride_id
                 ORDER BY r.ride_id DESC;
                """,
                (driver_id,),
            ).fetchall()
        return [dict(r) for r in rows]


# =========================================================================
# NEW SQL (added for the mobile app)
# =========================================================================

MOBILE_SQL = """
-- Passwords are never saved, only a salted hash of them (see api/auth.py)
CREATE TABLE IF NOT EXISTS accounts (
    user_id       INTEGER PRIMARY KEY,
    password_hash TEXT    NOT NULL CHECK (length(password_hash) > 40),
    FOREIGN KEY (user_id) REFERENCES users(user_id)
        ON DELETE CASCADE ON UPDATE CASCADE
) STRICT;

-- A driver can only have one active ride. A full ride is CLOSED with 0 seats left,
-- a ride the driver cancelled is CLOSED with seats left (so it doesn't count).
CREATE TRIGGER IF NOT EXISTS trg_rides_one_active_per_driver
BEFORE INSERT ON rides
BEGIN
    SELECT RAISE(ABORT, 'Finish or cancel your current ride first.')
    WHERE EXISTS (
        SELECT 1
          FROM rides
         WHERE driver_id = NEW.driver_id
           AND (status IN ('OPEN', 'IN_PROGRESS')
                OR (status = 'CLOSED' AND seats_available = 0))
    );
END;
"""
