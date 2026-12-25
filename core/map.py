import math
from ds.graph import Graph
from ds.doublylinkedlist import DoublyLinkedList
from ds.hashMap import HashMap
from data.map_data import NODES, EDGES
from core.dijkstra import dijkstra


class Map:
    def __init__(self):
        self.graph = Graph()
        self.load_from_map_data()
        self.route_cache = HashMap()

# haversine calculates distance around the sphere but real time distance needs to account for roads
# usually haversince distance multiplied by a factor of 1.3 to 1.4 gives us a good rough estimate of km distance
    def load_from_map_data(self, road_factor: float = 1.25):
        for name, (lat, lon) in NODES.items():
            # This follows the fuction call of add_node method where name acts like a node_id
            # and (lat,lon) act as data which was initially set as None as a default parameter

            # in map_data currently the data format is name of place as dictionary key and a tuple of (lat,lon)
            # as its value.
            self.graph.add_node(name, (lat, lon))
        for u, v in EDGES:
            lat1, lon1 = NODES[u]
            lat2, lon2 = NODES[v]
            # Multiply straight-line Haversine by ~1.25 to approximate real Lahore road distance
            distance_km = round(self.haversine(
                lat1, lon1, lat2, lon2) * road_factor, 2)
            self.graph.add_edge(u, v, distance_km)

# This method is static because it does not require self
    @staticmethod
    def haversine(lat1, lon1, lat2, lon2):
        R = 6371.0  # Earth radius in km
        phi1, phi2 = math.radians(lat1), math.radians(lat2)
        dphi = math.radians(lat2 - lat1)
        dlambda = math.radians(lon2 - lon1)

        a = (
            math.sin(dphi / 2) ** 2
            + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
        )
        return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    def find_nearest_node(self, lat, lon):
        nearest = None
        min_dist = float("inf")
        for name, (n_lat, n_lon) in self.graph.nodes.items():
            d = self.haversine(lat, lon, n_lat, n_lon)
            if d < min_dist:
                min_dist = d
                nearest = name
        return nearest, min_dist

# Dijkstra returns the total distance it takes to reach the end and a list of all the stops in between -
# we use our map_data already loaded in our graph and append those stops with their latitudes and logitudes
# becuase we need the fronted to show those stops accurately but also because
# that was not the duty of dijkstra - that is why we chose to add relavent data here instead of dijsktra dealing with it
    def get_route(self, start: str, end: str):
        key = start + "->" + end
        cache_route = self.route_cache.search(key)
    
        if cache_route is None:
            total_dist, path = dijkstra(self.graph, start, end)
            route = DoublyLinkedList()
            if total_dist is None:
                self.route_cache.insert(key,(None,route))
                return None, route

            for name in path:
                coords = self.graph.get_node_data(name)
                if coords is not None:
                    lat, lon = coords
                    route.insertAtEnd({"name": name, "lat": lat, "lon": lon})
            self.route_cache.insert(key,(total_dist,route.copy()))
        else:
            total_dist = cache_route[0]
            route = cache_route[1].copy()

        return total_dist, route
