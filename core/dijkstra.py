from ds.graph import Graph
from ds.minHeap import minHeap
from ds.stack import Stack


def dijkstra(graph: Graph, start: str, end: str):
    # 1. Initialize distances and parent pointers
    dist = {node: float("inf") for node in graph.nodes}
    parent = {node: None for node in graph.nodes}
    dist[start] = 0

    # 2. Seed the minHeap with the starting node: (distance, vertex_name)
    pq = minHeap()
    pq.insertInMinHeap((0, start))

    visited = set()

    # 3. Explore closest unvisited nodes first
    while len(pq.heap) > 0:
        current_dist, u = pq.extractMin()

        if u in visited:
            continue
        visited.add(u)

        # Stop early once we reach the destination
        if u == end:
            break

        # Check all outgoing roads from u
        for neighbor, weight in graph.adj.get(u, []):
            if neighbor in visited:
                continue

            new_dist = current_dist + weight

            # Relaxation step: found a shorter path to neighbor
            if new_dist < dist[neighbor]:
                dist[neighbor] = new_dist
                parent[neighbor] = u #type: ignore

                if pq.findIndex(neighbor) != -1:
                    pq.decreaseKey(neighbor, new_dist)
                else:
                    pq.insertInMinHeap((new_dist, neighbor))

    # If end is unreachable
    if dist.get(end, float("inf")) == float("inf"):
        return None, []

    # 4. Use Stack to reverse the parent trail into forward route order
    path_stack = Stack()
    curr = end
    while curr is not None:
        path_stack.Push(curr)
        curr = parent[curr]

    route = []
    while not path_stack.is_empty():
        node_name = path_stack.Pop()
        lat, lon = graph.nodes[node_name]
        route.append({"name": node_name, "lat": lat, "lon": lon})

    return dist[end], route