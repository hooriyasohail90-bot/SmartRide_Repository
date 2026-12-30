from typing import Any


class HashMap:

    def __init__(self, size=16):
        self.size = size
        self.hashTable: list[tuple[Any, Any] | int | None] = [None] * size
        self.slots = 0
        self.used = 0 

    def hashFunction(self, key):
        return hash(key) % self.size

    def loadFactor(self, slots: int):
        factor = float(slots) / self.size
        return factor

    def linearProbing(self, key):
        index = self.hashFunction(key)
        i = 0
        while self.hashTable[index] is not None and self.hashTable[index] != -1 and i != self.size:
            index = (index + 1) % self.size
            i += 1

        if self.hashTable[index] is None or self.hashTable[index] == -1:
            return index

        else:
            return None

        # average O(1): the load factor uses the count, so the table is never scanned to count items
    def insert(self, key, value):
        """ 
        first code tracked only sctive slots with data and did not account for indices with -1s
        so whe the table was filled load factor would still be less. used variable stores actual used slots to trigger rehashing when it is 
        actually appropriate. 
        """
        if self.search(key) is None:
            if self.loadFactor(self.used) >= 0.7:
                self.rehashTable()

            index = self.hashFunction(key)
            if self.hashTable[index] is not None and self.hashTable[index] != -1:
                index = self.linearProbing(key)
            if index is not None:
                if self.hashTable[index] is None:
                    self.used += 1  # a deleted (-1) place was already counted
                self.hashTable[index] = (key, value)
                self.slots += 1

    def search(self, key):
        index = self.hashFunction(key)
        i = 0
        while self.hashTable[index] is not None and i != self.size:
            slot = self.hashTable[index]
            if isinstance(slot, tuple) and slot[0] == key:
                return slot[1]
            index = (index + 1) % self.size
            i += 1

        return None

    def delete(self, key):
        index = self.hashFunction(key)
        i = 0
        while self.hashTable[index] is not None and i != self.size:
            slot = self.hashTable[index]
            if isinstance(slot, tuple) and slot[0] == key:
                self.hashTable[index] = -1
                self.slots -=1
                return True
            index = (index + 1) % self.size
            i += 1
        return False

        # O(n), but it runs so rarely that insert stays O(1) on average
    def rehashTable(self):
        oldHashTable = self.hashTable
        if self.loadFactor(self.slots) >= 0.35:
            self.size *= 2  # really full. Otherwise only the deleted places are cleaned out
        self.hashTable = [None] * self.size
        self.slots = 0
        self.used = 0
        for slot in oldHashTable:
            if isinstance(slot, tuple):
                self.insert(slot[0], slot[1])
