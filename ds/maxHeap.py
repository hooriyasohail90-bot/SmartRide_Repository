class maxHeap:
    def __init__(self, arr=None):  # Constructor to initialize the maxHeap
        if arr is None:
            self.heap = []
        else:
            self.heap = arr.copy()
            n = len(self.heap)
            for i in range(n // 2 - 1, -1, -1):
                self.maxHeapify(i)


# move downward to find group's correct position in heap

    def maxHeapify(self, i):
        left = 2*i+1
        right = 2*i+2
        largest = i
        n = len(self.heap)

        if left < n and self.heap[left][0] > self.heap[largest][0]:
            largest = left
        if right < n and self.heap[right][0] > self.heap[largest][0]:
            largest = right

        if largest != i:
            self.heap[largest], self.heap[i] = self.heap[i], self.heap[largest]
            self.maxHeapify(largest)

# for building the maxHeap from an array

    def buildMaxHeap(self, arr):
        self.heap = arr.copy()
        n = len(self.heap)

        for i in range(n // 2 - 1, -1, -1):
            self.maxHeapify(i)


# insert a group then move to its correct position in the maxHeap

    def insertInMaxHeap(self, vertex):
        self.heap.append(vertex)
        i = len(self.heap) - 1
        while i > 0:
            parent = (i - 1) // 2
            if self.heap[parent][0] < self.heap[i][0]:
                self.heap[parent], self.heap[i] = self.heap[i], self.heap[parent]
                i = parent
            else:
                break

# viewing and removing the maximum element from the maxHeap
# for getting the highest score group

    def extractMax(self):
        n = len(self.heap)
        if n <= 0:
            return "Heap is empty"
        else:
            maximum = self.heap[0]
            self.heap[0] = self.heap[n-1]
            self.heap.pop()
            if len(self.heap) > 0:
                self.maxHeapify(0)
            return maximum

# finding a vertex in heap

    def findIndex(self, vertex):
        for i in range(len(self.heap)):
            if self.heap[i][1] == vertex:
                return i
        return -1

# updating the group's old score with new score

    def increaseKey(self, vertex, newValue):
        index = self.findIndex(vertex)
        if index == - 1:
            return "No vertex exist"
        elif self.heap[index][0] > newValue:
            return "The new distance is smaller than previous"
        else:
            self.heap[index] = (newValue, vertex)
            while index > 0:
                parent = (index - 1) // 2
                if self.heap[parent][0] < self.heap[index][0]:
                    self.heap[parent], self.heap[index] = self.heap[index], self.heap[parent]
                    index = parent
                else:
                    break
