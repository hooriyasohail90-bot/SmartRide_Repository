class minHeap:
    def __init__(self, arr=None):  # Constructor to initialize the minHeap
        if arr is None:
            self.heap = []
        else:
            self.heap = arr.copy()
            n = len(self.heap)
            for i in range(n // 2 - 1, -1, -1):
                self.minHeapify(i)

# insert a vertex then move to its correct position in the minHeap

    def insertInMinHeap(self, ver):
        self.heap.append(ver)
        i = len(self.heap) - 1
        while i > 0:
            parent = (i - 1) // 2
            if self.heap[parent][0] > self.heap[i][0]:
                self.heap[parent], self.heap[i] = self.heap[i], self.heap[parent]
                i = parent
            else:
                break

# for building the minHeap from an array

    def buildMinHeap(self, arr):
        self.heap = arr.copy()
        n = len(self.heap)

        for i in range(n // 2 - 1, -1, -1):
            self.minHeapify(i)

# viewing and removing the minimum element from the minHeap
# for getting the smallest distance of vertex from the source vertex

    def extractMin(self):
        n = len(self.heap)
        if n <= 0:
            return "Heap is empty"
        else:
            mininmum = self.heap[0]
            self.heap[0] = self.heap[n-1]
            self.heap.pop()
            if len(self.heap) > 0:
                self.minHeapify(0)

            return mininmum

# move downward to find vertex's correct position in heap

    def minHeapify(self, i):
        n = len(self.heap)
        left = 2 * i + 1
        right = 2 * i + 2
        smallest = i
        if (left < n and self.heap[left][0] < self.heap[smallest][0]):
            smallest = left

        if (right < n and self.heap[right][0] < self.heap[smallest][0]):
            smallest = right

        if smallest != i:
            self.heap[i], self.heap[smallest] = self.heap[smallest], self.heap[i]
            self.minHeapify(smallest)

#  only for viewing minimum element in the minHeap without removing it

#     def getMin(self):
#         return self.heap[0] if len(self.heap) > 0 else "Heap is empty"

# finding a vertex in heap

    def findIndex(self, vertex):
        for i in range(len(self.heap)):
            if self.heap[i][1] == vertex:
                return i
        return -1

# updating the vertex's old distance with new distance

    def decreaseKey(self, vertex, newValue):
        index = self.findIndex(vertex)
        if index == -1:
            return "Vertex not found in the heap"
        if newValue > self.heap[index][0]:
            return "New value is greater than current value"
        self.heap[index] = (newValue, vertex)
        while index > 0:
            parent = (index - 1) // 2
            if self.heap[parent][0] > self.heap[index][0]:
                self.heap[parent], self.heap[index] = self.heap[index], self.heap[parent]
                index = parent
            else:
                break
