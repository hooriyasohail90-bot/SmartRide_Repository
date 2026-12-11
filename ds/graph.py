"""
This graph is an ajdacency list built with dictionary of lists.
Dict maps each location name to a list of (neighbor, weight) tuples.
 
"""
class Graph:
    def __init__(self):
        self.nodes = {}  # name -> (lat, lon)
        self.adj = {}    # name -> list of (neighbor_name, distance_km)

    def add_node(self, name, lat, lon):
        self.nodes[name] = (lat, lon)
        if name not in self.adj:
            self.adj[name] = []

    def add_edge(self, u, v, weight):
        self.adj[u].append((v, weight))
        self.adj[v].append((u, weight))  # undirected road
        