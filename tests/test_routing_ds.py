# Run from Smartride/ root via: uv run python -m tests.test_routing_ds
from ds.minHeap import minHeap
from ds.doublylinkedlist import DoublyLinkedList
from core.map import Map


def test_min_heap():
    h = minHeap()
    h.insertInMinHeap((12.0, "A"))
    h.insertInMinHeap((4.5, "B"))
    h.insertInMinHeap((8.0, "C"))
    h.decreaseKey("A", 2.0)

    first = h.extractMin()
    second = h.extractMin()
    assert first == (2.0, "A"), f"Expected (2.0, 'A'), got {first}"
    assert second == (4.5, "B"), f"Expected (4.5, 'B'), got {second}"


def test_doubly_linked_list():
    dll = DoublyLinkedList()
    dll.insertAtEnd("Stop 1")
    dll.insertAtEnd("Stop 2")
    dll.insertAtEnd("Stop 3")
    dll.deleteNode("Stop 2")
    assert dll.to_list() == ["Stop 1", "Stop 3"]


def test_map_and_dijkstra():
    m = Map()
    dist, route_dll = m.get_route("UET Lahore", "Kalma Chowk")
    stops = route_dll.to_list()

    assert dist is not None and dist > 0
    assert len(stops) >= 2
    assert stops[0]["name"] == "UET Lahore"
    assert stops[-1]["name"] == "Kalma Chowk"

    nearest, snap_km = m.find_nearest_node(31.5050, 74.3350)
    assert nearest is not None and snap_km >= 0


if __name__ == "__main__":
    test_min_heap()
    test_doubly_linked_list()
    test_map_and_dijkstra()
    print("All tests passed!")