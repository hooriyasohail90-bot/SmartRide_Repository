from fastapi import requests
from typing import Iterator
from core.map import Map
from core.models import User, DriverProfile, Ride, RideRequest
from ds.hashMap import HashMap
from ds.queue import Queue
from ds.maxHeap import maxHeap
from ds.doublylinkedlist import DoublyLinkedList
from core.greedy import greedy


class RideManager:
    FARE_PER_KM = 30  # Rs. 30 per kilometre
    VEHICLE_CAPACITY = 4  # max capacity 4

    def __init__(self, map_service: Map | None = None, initial_capacity: int = 16):
        self.map = map_service if map_service is not None else Map()
        self.rides = HashMap(initial_capacity)
        self._next_ride_id = 1
        self._next_request_id = 1
        self.pending_requests = Queue()

    def _get_ride(self, ride_id: int) -> Ride | None:
        return self.rides.search(ride_id)

    def _iter_active_rides(self) :
        rides = []
        for slot in self.rides.hashTable:
            if isinstance(slot, tuple):
                rides.append(slot[1])
        return rides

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
            raise ValueError(
                f"No valid route found between '{start}' and '{end}'.")

        self._next_ride_id += 1
        self.rides.insert(ride_id, ride)
        return ride
 # -- Rider cancels a ride ----
    def cancel_ride(self, ride_id: int,requestId:int) -> bool:
        ride = self._get_ride(ride_id)
        if ride is None :
            return False           
        for req in ride.request_list:
            if req.request_id == requestId:
                ride.request_list.delete_node(req)
                req.ride_id = None
                req.status = "CANCELLED"                
                return True

        for request in ride.passengers:
            if request.request_id == requestId:
                ride.passengers.remove(request)
                ride.seats_available += request.seats_needed
                req.ride_id = None              
                request.status = "CANCELLED"
                self.recalculate_fares(ride_id)
                
                return True
        return False 
    
 # -- Ride completed 
    def completedRide(self,ride_id):
        ride = self._get_ride(ride_id)
        if ride is None or ride.status != "IN_PROGRESS":
            return False
        ride.status ="COMPLETED"
        ride.passengers.clear()
        while not ride.request_list.is_empty():
            self.pending_requests.Enqueue(ride.request_list.get_head())
            ride.request_list.delete_at_head()
        return True

 # -- A ride started
    def startRide(self,ride_id:int):
        ride = self._get_ride(ride_id)
        if ride is None:
            raise ValueError(f"Ride {ride_id} not found.")
        if ride.status not in ("OPEN", "FULL"):
             raise ValueError("Ride is not available to start.")
        if not ride.passengers :
            raise ValueError("Atleast one request  needed for ride")
        ride.status ="IN_PROGRESS"

        return ride

    # ---  Rider Submits a Ride Request (FIFO Queue) ---

    def submitRequest(self, rider, pickup, dropoff, seat_needed) -> RideRequest:
        if (seat_needed <= 0):
            raise ValueError("seat_needed must be at least 1.")
        if (pickup == dropoff):
            raise ValueError("pickup and dropoff locations must be different.")
        if (seat_needed > self.VEHICLE_CAPACITY):
            raise ValueError("Seats needed for then vehicle capacity")
        if (self.map.graph.has_node(pickup) and self.map.graph.has_node(dropoff)):
            if (self.map.get_route(pickup, dropoff)[0] is None):
                raise ValueError(
                    f"No valid route found between '{pickup}' and '{dropoff}'.")
            request = RideRequest(self._next_request_id, rider, pickup,
                                  dropoff, ride_id=None, seats_needed=seat_needed)
            self.pending_requests.Enqueue(request)
            self._next_request_id += 1
            return request
        else:
            raise ValueError(
                f"No valid route found between '{pickup}' and '{dropoff}'.")

    # --- Group formation using greedy algorithm and fare is calculated for formed group ---
    def formGroup(self):
        requests = []
        groups_Formed = []
        while not self.pending_requests.is_empty():
            requests.append(self.pending_requests.Dequeue())
        while requests:
            (group, finalRoute, totalDistance, requests) = greedy(
                requests, self.map, self.VEHICLE_CAPACITY)
            if not group:
                break
            groupFormed = (group, finalRoute, totalDistance)
            self.fareCalculate(group, totalDistance)
            groups_Formed.append(groupFormed)

        for request in requests:
            self.pending_requests.Enqueue(request)
        return groups_Formed

    # --- Fare calculation

    def fareCalculate(self, group: list[RideRequest], finalRouteDistance):
        totalFare = finalRouteDistance * self.FARE_PER_KM
        totalSeats = sum(request.seats_needed for request in group)
        individualFare = totalFare / totalSeats

        for request in group:
            request.fare = individualFare * request.seats_needed

    def rankGroupsByScore(self):  # ranks request  groups from hiher to lower score
        groups = self.formGroup()
        rankedGroups = []
        scoreHeap = maxHeap()
        for group, route, distance in groups:
            occupiedSeats = sum(request.seats_needed for request in group)
            U = float(occupiedSeats / self.VEHICLE_CAPACITY) * 100
            D = (1 / float(1 + distance)) * 100
            score = 0.7 * U + 0.3 * D
            scoreHeap.insertInMaxHeap((score, group, route, distance))

        while scoreHeap.heap:
            # rankedGroup = tuple (score,group,route,distance)
            rankedGroups.append(scoreHeap.extractMax())
        return rankedGroups

# groups sorted with score are matched to the ride requests
# checks the drive and group route and send to ride.requestList for acceptamce from driver

    def matchGroupWithRide(self):
        matches = []
        assignedRides = set()
        groups = self.rankGroupsByScore()

        for score, group, route, distance in groups:
            if any(request.ride_id is not None for request in group):
                continue
            ride = self.find_rides(group, route, distance, assignedRides)
            if ride is not None and ride.ride_id not in assignedRides:
                for request in group:

                    ride.request_list.insert_at_end(request)
                    request.ride_id = ride.ride_id

                matches.append((group, ride))
                assignedRides.add(ride.ride_id)
            else:
                for request in group:
                    self.pending_requests.Enqueue(request)

        return matches

    # --- 2. Rider Searches & Ranks Available Rides (Greedy + maxHeap) ---

    # finds suitable driver rides for a group.
    def find_rides(self, group: list[RideRequest], group_route, distance, assignedride) -> Ride | None:
        compatibleRide = maxHeap()
        seatsRequiredforGroup = sum(request.seats_needed for request in group)

        for ride in self._iter_active_rides():

            if ride.ride_id in assignedride:
                continue
            isCompatible = True
            if ride.status != "OPEN" or ride.seats_available < seatsRequiredforGroup:
                continue
            driverStops = [stop["name"] for stop in ride.route]
            for request in group:
                if request.pickup not in driverStops or request.dropoff not in driverStops:
                    isCompatible = False
                if not isCompatible:
                    break
                pickupIndex = driverStops.index(request.pickup)
                dropoffIndex = driverStops.index(request.dropoff)
                if pickupIndex >= dropoffIndex:
                    isCompatible = False
                if not isCompatible:
                    break

            if not isCompatible:
                continue

            U = float(seatsRequiredforGroup / ride.seats_available) * 100
            D = (1 / float(1 + abs(ride.total_dist_km - distance))) * 100
            score = 0.7 * U + 0.3 * D

            compatibleRide.insertInMaxHeap((score, ride))

        if compatibleRide.heap:
            score, bestRide = compatibleRide.extractMax() # type: ignore
            return bestRide

        return None

    # --- 3. Rider Requests Ride & Driver Accepts Next FIFO Request ---

# handles an individual request  requesting an existing ride (request_ride).

    def request_ride(self, ride_id: int, rider: User, pickup: str, dropoff: str, seats_needed: int = 1) -> RideRequest:
        ride = self._get_ride(ride_id)
        if ride is None:
            raise ValueError(f"Ride {ride_id} not found.")
        if ride.status != "OPEN":
            raise ValueError(f"Ride {ride_id} is not open for requests.")
        if seats_needed <= 0:
            raise ValueError("seats_needed must be at least 1.")
        if seats_needed > ride.seats_available:
            raise ValueError("Not enough seats available on this ride.")
        if pickup == dropoff:
            raise ValueError("Invalid Route")
        driverStops = [stop["name"] for stop in ride.route]
        if pickup not in driverStops or dropoff not in driverStops:
            raise ValueError("your route does not align with ride route")
        if driverStops.index(pickup) >= driverStops.index(dropoff):
            raise ValueError("Pickup must come before dropoff.")
            
        req = RideRequest(self._next_request_id,
                          rider, pickup, dropoff, ride_id, seats_needed)

        self._next_request_id += 1
        ride.request_list.insert_at_end(req)
        return req

# handles group ride request
    def requestGroupRide(self, ride_id: int, group: list[RideRequest]) -> list[RideRequest]:

        ride = self._get_ride(ride_id)
        if ride is None:
            raise ValueError(f"Ride {ride_id} not found.")
        if ride.status != "OPEN":
            raise ValueError(f"Ride {ride_id} is not open for requests.")
        if not group:
            raise ValueError("Group member must be at least 1.")

        seats = sum(request .seats_needed for request in group)
        if ride.seats_available < seats:
            raise ValueError("Not enough seats available on this ride.")
        if seats <= 0:
            raise ValueError("seats_needed must be at least 1.")
        driverStops = [stop["name"] for stop in ride.route]
        for request in group:
            if request .pickup not in driverStops or request .dropoff not in driverStops:
                raise ValueError("your route does not align with ride route")
            if driverStops.index(request .pickup) >= driverStops.index(request .dropoff):
                raise ValueError("Pickup must come before dropoff.")

        for request in group:
            if request .ride_id is not None:
                raise ValueError(
                    f"Request {request .request_id} is already assigned to a ride.")

        request_ids = [request .request_id for request in group]
        if len(request_ids) != len(set(request_ids)):
            raise ValueError("Duplicate requests found in group.")

        for request in group:
            ride.request_list.insert_at_end(request )
            request .ride_id = ride_id

        return group

# When a driver rejects a request then the request is sent to other drivers
    def rematchRequest(self, request: RideRequest):
        for ride in self._iter_active_rides():
            if ride.ride_id in request.rejectedRide_ids:
                continue
            if ride.seats_available <= 0:
                continue
            if ride.seats_available < request.seats_needed:
                continue
            if ride.status != "OPEN":
                continue
            driverStops = [stop["name"] for stop in ride.route]
            if request.pickup not in driverStops or request.dropoff not in driverStops:
                continue
            if driverStops.index(request.pickup) >= driverStops.index(request.dropoff):
                continue
            request.ride_id = ride.ride_id
            ride.request_list.insert_at_end(request)
            break
        if request.ride_id is None:
             self.pending_requests.Enqueue(request)
       
        return request
# When a driver rejects a group then the request is sent to other drivers
    def rematchGroup(self, group: list[RideRequest]):
        seats = sum(request .seats_needed for request in group)
        if all(request .ride_id is None for request in group):
            for ride in self._iter_active_rides():
                countRequest = 0
                if ride.seats_available < seats:
                    continue
                if ride.seats_available <= 0:
                    continue
                if ride.status != "OPEN":
                    continue  
                driverStops = [stop["name"] for stop in ride.route]
                for request in group:
                    if ride.ride_id in request .rejectedRide_ids:
                        break
                    if request .pickup not in driverStops or request .dropoff not in driverStops:
                        break
                    if driverStops.index(request .pickup) >= driverStops.index(request .dropoff):
                        break
                    countRequest += 1

                if  countRequest == len(group):
                    for request in group:
                        request.ride_id = ride.ride_id
                        ride.request_list.insert_at_end(request )
                    break
            if any(request .ride_id is None for request in group):
                for request in group:
                            self.pending_requests.Enqueue(request )
        
        return group

    # handles driver acceptance for rider.

    def accept_request(self, ride_id: int, request_id: int) -> RideRequest:
        ride = self._get_ride(ride_id)
        if ride is None:
            raise ValueError(f"Ride {ride_id} not found.")
        req = None
        for r in ride.request_list:
            if r.request_id == request_id:
                req = r
        if req is None:
            raise ValueError(
                f"Pending request {request_id} not found on ride {ride_id}.")

        if req.status != "PENDING":
            raise ValueError("Request is not pending.")

        if req.seats_needed > ride.seats_available:
            req.status = "REJECTED_NO_SEATS"
            raise ValueError(
                "Not enough seats remaining to accept this request.")

        req.status = "ACCEPTED"
        ride.seats_available -= req.seats_needed
        ride.passengers.append(req)
        ride.request_list.delete_node(req)
        self.recalculate_fares(ride.ride_id)
        if ride.seats_available == 0:
            ride.status = "FULL"
        return req

    # handles driver acceptance for group.
    def acceptGroup(self, ride_id: int, group: list[RideRequest]) -> list[RideRequest]:
        ride = self._get_ride(ride_id)
        if ride is None:
            raise ValueError(f"Ride {ride_id} not found.")
        if not group:
            raise ValueError("Group member must be at least 1.")
        for request in group:
            if request .status != "PENDING":
                raise ValueError("Not all group requests are pending.")
                
        for request in group:
            if request .ride_id != ride.ride_id:
                raise ValueError("Not all request s ride id same")
        seats = sum(request .seats_needed for request in group)
        if ride.seats_available < seats:
            raise ValueError("Not enough seats available on this ride.")
        for request in group:
            request .status = "ACCEPTED"
            ride.passengers.append(request )
            ride.request_list.delete_node(request )
        self.recalculate_fares(ride_id)
        ride.seats_available -= seats
        if ride.seats_available == 0:
            ride.status = "FULL"
        return group

# driver rejects a request
    def rejectRequest(self, rideId: int, requestId: int):
        ride = self._get_ride(rideId)
        if ride is None:
            raise ValueError(f"Ride {rideId} not found.")
        req: RideRequest = None # type: ignore

        for r in ride.request_list:
            if r.request_id == requestId:
                req = r
                break
        if req is None:
            raise ValueError(
                f"Pending request {requestId} not found on ride {rideId}.")
        if req.status == "PENDING":
            ride.request_list.delete_node(req)
            req.ride_id = None
        else:
            raise ValueError("Request is not pending.")

        if rideId not in req.rejectedRide_ids:
            req.rejectedRide_ids.append(rideId)
            self.rematchRequest(req)

        return req

# driver rejects a group request
    def rejectGroupRequest(self, rideId: int, group: list[RideRequest]):
        ride = self._get_ride(rideId)
        if ride is None:
            raise ValueError(f"Ride {rideId} not found.")
        if not group:
            raise ValueError("Group cannot be empty.")
        for request in group:
            if request .ride_id != rideId:
                raise ValueError("request does not belong to this ride.")

            if request .status != "PENDING":
                raise ValueError("All group requests must be pending.")

        for request in group:
            if request in ride.request_list:
                ride.request_list.delete_node(request )
                request .ride_id = None
                
        for passenger in group:
            passenger.status == "PENDING" # type: ignore
            ride.request_list.delete_node(passenger)
            passenger.ride_id = None

            if rideId not in request .rejectedRide_ids:
                request .rejectedRide_ids.append(rideId)

        self.rematchGroup(group)
        return group

    # if new request  added recalculte fare

    def recalculate_fares(self, rideId):
        ride = self._get_ride(rideId)
        if ride is None:
            raise ValueError(f"Ride {rideId} not found.")
        requests: list[RideRequest] = ride.requests

        if not requests:
            return
        self.fareCalculate(requests, ride.total_dist_km)        

    # def _ensure_stops_in_route(self, route_dll: DoublyLinkedList, pickup: str, dropoff: str):
    #     existing_names = [stop["name"] for stop in route_dll]

    #     if pickup not in existing_names and pickup in self.map.graph.nodes:
    #         coords = self.map.graph.get_node_data(pickup)
    #         if coords is not None:
    #             lat, lon = coords
    #         route_dll.insertNode(1, {"name": pickup, "lat": lat, "lon": lon})
    #         existing_names.insert(1, pickup)

    #     if dropoff not in existing_names and dropoff in self.map.graph.nodes:
    #         coords = self.map.graph.get_node_data(dropoff)
    #         if coords is not None:
    #             lat, lon = coords
    #         p_idx = existing_names.index(
    #             pickup) if pickup in existing_names else 0
    #         route_dll.insertNode(
    #             p_idx + 1, {"name": dropoff, "lat": lat, "lon": lon})
