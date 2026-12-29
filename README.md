# SmartRide

A carpooling system for Lahore, built for the Data Structures and Algorithms course at UET Lahore.
People sign up as riders and can add a driver profile. Drivers post rides, riders join them, and fares are split by the distance each rider travels.

To run it, see [HOW_TO_RUN.txt](HOW_TO_RUN.txt). [CHANGES.txt](CHANGES.txt) lists what is new.

## Layers

| Folder | Job |
|---|---|
| `ui/` | The mobile app screens and map. Shows data and sends taps to the API. |
| `api/` | `main.py` has the routes. `auth.py` checks passwords and logins. `service.py` saves to the database, then updates memory. |
| `core/` | The rules: routes, matching, fares, seats. Never touches the database. |
| `ds/` | Our own data structures. |
| `data/` | The SQLite database and the Lahore map data. |
| `tests/` | Tests for all of the above. |

## Data structures

| Structure | Where it is used |
|---|---|
| Graph (adjacency list) | 20 Lahore places and the roads between them |
| Min heap | Dijkstra's shortest path |
| Max heap | Picks the best ride or group by score |
| Hash map | Finds users, rides, saved routes and logins by key |
| Doubly linked list | The stops of a ride, in order |
| Linked list | Requests waiting for a driver's answer |
| Queue | Riders who have no ride yet |
| Stack | The driver's latest accept and reject decisions |

## Limits

- Each person can have one trip at a time, as a driver or as a rider.
- A driver can't cancel a ride once every seat is taken.
- There is no live GPS. The moving car is simulated from the time the ride started.
- Distances are straight lines between places times 1.25, not real road distances.
- The waiting queue and recent decisions are kept in memory, so they are lost when the app stops.
  Everyone also has to log in again.
  Users, passwords (hashed), rides, requests and fares are saved.
