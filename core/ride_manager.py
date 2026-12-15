from core.map import Map
from core.models import User, DriverProfile, Ride, RideRequest
from ds.hashMap import HashMap
from ds.queue import Queue
from ds.maxHeap import maxHeap
from ds.doublylinkedlist import DoublyLinkedList
     
class RideManager:
    def __init__(self, map_service: Map | None = None, initial_capacity: int = 16):
        self.map = map_service if map_service is not None else Map()
        self.rides = HashMap(initial_capacity)
        self._next_ride_id = 1
        self._next_request_id = 1

    def _get_ride(self, ride_id: int) -> Ride | None:
        return self.rides.search(ride_id)

    def _iter_active_rides(self):
        for slot in self.rides.hashTable:
            if isinstance(slot, tuple):
                yield slot[1]

    # --- 1. Driver Posts a Ride ---

    def make_ride(self, driver: User, start: str, end: str, seats_available: int) -> Ride:
        if not isinstance(driver.driver_profile, DriverProfile):
            raise ValueError("Driver Profile is not set.")
        if seats_available <= 0:
            raise ValueError("seats_available must be at least 1.")
        if seats_available > driver.driver_profile.capacity:
            raise ValueError("seats_available exceeds vehicle capacity.")

        ride_id = self._next_ride_id
        ride = Ride(self.map, ride_id, driver, start, end, seats_available)
        if ride.total_dist_km is None:
            raise ValueError(f"No valid route found between '{start}' and '{end}'.")

        self._next_ride_id += 1
        self.rides.insert(ride_id, ride)
        return ride

    def cancel_ride(self, ride_id: int) -> bool:
        return self.rides.delete(ride_id)

    # --- 2. Rider Searches & Ranks Available Rides (Greedy + maxHeap) ---
    """ Dear Amna,
            You may implement you greedy algorithim in a separate file and call it here """
    # def find_rides(self, pickup: str, dropoff: str, seats_needed: int = 1) -> list[dict]:
    #     heap = maxHeap()

    #     for ride in self._iter_active_rides():
    #         if ride.status != "OPEN" or ride.seats_available < seats_needed:
    #             continue

    #         stops = [stop["name"] for stop in ride.route]

    #         if pickup in stops and dropoff in stops:
    #             p_idx = stops.index(pickup)
    #             d_idx = stops.index(dropoff)
    #             if p_idx < d_idx:
    #                 seat_fit = seats_needed / ride.seats_available
    #                 score = round((seat_fit * 100) - ride.total_dist_km, 2)
    #                 heap.insertInMaxHeap((score, ride.ride_id, ride))

    #     ranked = []
    #     while len(heap.heap) > 0:
    #         score, _, ride = heap.extractMax()
    #         result = ride.to_dict()
    #         result["match_score"] = score
    #         ranked.append(result)

    #     return ranked

    # --- 3. Rider Requests Ride & Driver Accepts Next FIFO Request ---

    def request_ride(self, ride_id: int, rider: User, pickup: str, dropoff: str, seats_needed: int = 1) -> RideRequest:
        ride = self._get_ride(ride_id)
        if ride is None:
            raise ValueError(f"Ride {ride_id} not found.")
        if ride.status != "OPEN":
            raise ValueError(f"Ride {ride_id} is not open for requests.")
        if seats_needed > ride.seats_available:
            raise ValueError("Not enough seats available on this ride.")
        
        """ Dear Amna,
        IF FARE CALCULATION FUNCTION WRITTEN CALCULATE HERE FOR RIDER AND ADD IN PARAMETERS BELOW """

        req = RideRequest(self._next_request_id, ride_id, rider,pickup,dropoff,seats_needed)
        self._next_request_id += 1
        ride.request_list.insert_at_end(req)
        return req

    def accept_request(self, ride_id: int, request_id: int) -> RideRequest:
        ride = self._get_ride(ride_id)
        if ride is None:
            raise ValueError(f"Ride {ride_id} not found.")

        for r in ride.request_list:
            if r.request_id == request_id:
                req = r
        
        if req is None:
            raise ValueError(f"Pending request {request_id} not found on ride {ride_id}.")

        if req.seats_needed > ride.seats_available:
            req.status = "REJECTED_NO_SEATS"
            raise ValueError("Not enough seats remaining to accept this request.")

        req.status = "ACCEPTED"
        ride.seats_available -= req.seats_needed
        ride.passengers.append(req)
        self._ensure_stops_in_route(ride.route, req.pickup, req.dropoff)

        if ride.seats_available == 0:
            ride.status = "FULL"

        return req

    def _ensure_stops_in_route(self, route_dll: DoublyLinkedList, pickup: str, dropoff: str):
        existing_names = [stop["name"] for stop in route_dll]

        if pickup not in existing_names and pickup in self.map.graph.nodes:
            coords = self.map.graph.get_node_data(pickup) 
            if coords is not None:
                lat, lon = coords
            route_dll.insertNode(1, {"name": pickup, "lat": lat, "lon": lon})
            existing_names.insert(1, pickup)

        if dropoff not in existing_names and dropoff in self.map.graph.nodes:
            coords = self.map.graph.get_node_data(dropoff) 
            if coords is not None:
                lat, lon = coords
            p_idx = existing_names.index(pickup) if pickup in existing_names else 0
            route_dll.insertNode(p_idx + 1, {"name": dropoff, "lat": lat, "lon": lon})