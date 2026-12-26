from typing import Any


class HashMap:

    def __init__(self, size=16):
        self.size = size
        self.hashTable: list[tuple[Any, Any] | int | None] = [None] * size
        self.slots = 0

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

    def insert(self, key, value):
        if self.search(key) is None:
            load = self.loadFactor(self.slots)
            if load >= 0.7:
                self.rehashTable()

            index = self.hashFunction(key)
            if self.hashTable[index] is None or self.hashTable[index] == -1:
                self.hashTable[index] = (key, value)
                self.slots += 1
            else:
                index = self.linearProbing(key)
                if index is not None:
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

    def rehashTable(self):
        self.slots = 0
        oldHashTable = self.hashTable
        self.size *= 2
        self.hashTable = [None] * self.size
        for slot in oldHashTable:
            if slot is not None and slot != -1:
                if isinstance(slot, tuple):  # was giving type error hence needed to be added
                    key, value = slot
                index = self.hashFunction(key)
                if self.hashTable[index] is None or self.hashTable[index] == -1:
                    self.hashTable[index] = (key, value)
                    self.slots += 1
                else:
                    index = self.linearProbing(key)
                    if index is not None:
                        self.hashTable[index] = (key, value)
                        self.slots += 1
