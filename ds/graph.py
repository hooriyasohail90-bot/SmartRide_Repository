"""
This graph is an ajdacency list built with dictionary of lists.
Dict maps each location name to a list of (neighbor, weight) tuples.
 
"""
from ds.linkedlist import LinkedList

class Graph:
    def __init__(self):
        self.nodes = {}  # node_id -> with optional metadata (lat, lon)
        self.adj = {}    # node_id -> list of (neighbor_name, distance_km)

    def add_node(self, node_id, data=None):
        self.nodes[node_id] = data
        if node_id not in self.adj:
            self.adj[node_id] = LinkedList()

    def add_edge(self, u, v, weight):
        if u not in self.nodes:
            self.add_node(u)
        if v not in self.nodes:
            self.add_node(v)
        self.adj[u].insert_at_end((v, weight))
        self.adj[v].insert_at_end((u, weight))  # undirected road
        
    def get_node_data(self, node_id):
        if node_id in self.nodes:
            return self.nodes[node_id]
        else: return None
        
    def has_node (self, node_id):
        return node_id in self.nodes
    
    def get_all_nodes(self):
        all_nodes_list = []
        for node in self.nodes:
            data = self.get_node_data(node)
            all_nodes_list.append({"node_id": node, "data": data})
        return all_nodes_list
    
    def get_all_edges(self):
        edges_list = []
        visited_pairs = set()
        for u, neighbors in self.adj.items():
            # neighbors is a LinkedList
            for v, weight in neighbors:
                # we use frozen set to avoid Pylance errors of datatype mismatch,
                # initiall our approach was to use sorted(), but in forzenset {u,v} == {v,u} making it convinient here
                pair = frozenset({u,v})
                if pair not in visited_pairs:
                    visited_pairs.add(pair)
                    edges_list.append({"from": u, "to": v, "weight": weight})
        return edges_list