import math
from ds.graph import Graph
from data.map_data import NODES

class Map:
    def __init__(self):
        self.graph = Graph()
        
    def load_from_map_data(self):
        for name in NODES:
            self.graph.add_node(name,name[0],name[1])
        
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