class hashMap:

    def __init__(self, size):
        self.size = size
        self.hashTable = [None] * size

    def hashFunction(self, requestId):
        return requestId % self.size

    def loadFactor(self):
        count = 0
        for request in self.hashTable:
            if request is not None and request != -1:
                count += 1

        factor = float(count) / self.size
        return factor

    def linearProbing(self, requestId):
        index = self.hashFunction(requestId)
        i = 0
        while self.hashTable[index] is not None and self.hashTable[index] != -1 and i != self.size:
            index = (index + 1) % self.size
            i += 1

        if self.hashTable[index] is None or self.hashTable[index] == -1:
            return index

        else:
            return None

    def insert(self, request):
        index = self.hashFunction(request[0])
        if self.search(request[0]) is None:
            load = self.loadFactor()
            if load >= 0.7:
                self.rehashTable()

            if self.hashTable[index] is None or self.hashTable[index] == -1:
                self.hashTable[index] = request
            else:
                index = self.linearProbing(request[0])
                if index is not None:
                    self.hashTable[index] = request

    def search(self, requestId):
        index = self.hashFunction(requestId)
        i = 0
        while self.hashTable[index] is not None and i != self.size:
            if self.hashTable[index] != -1:
                if self.hashTable[index][0] == requestId:
                    return index
            index = (index + 1) % self.size
            i += 1

        return None

    def delete(self, requestId):
        index = self.search(requestId)
        if index is not None:
            self.hashTable[index] = - 1

    def rehashTable(self):
        oldHashTable = self.hashTable
        self.size *= 2
        self.hashTable = [None] * self.size
        for request in oldHashTable:
            if request is not None and request != -1:
                index = self.hashFunction(request[0])
                if self.hashTable[index] is None or self.hashTable[index] == -1:
                    self.hashTable[index] = request
                else:
                    index = self.linearProbing(request[0])
                    if index is not None:
                        self.hashTable[index] = request
