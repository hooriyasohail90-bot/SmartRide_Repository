class Node:
    def __init__(self, data):
        self.data = data
        self.prev: Node | None = None
        self.next: Node | None = None


class DoublyLinkedList:
    def __init__(self):
        self.head: Node | None = None
        
    def __iter__(self):
        current = self.head
        while current is not None:
            yield current.data
            current = current.next
            
    def __contains__(self, x):  # search for data value x in the list
        temp = self.head
        while temp is not None:
            if temp.data == x:
                return True
            temp = temp.next
        return False

    def IsEmpty(self):
        if self.head is None:
            return True
        else:
            return False

    def insertAtHead(self, x):
        n = Node(x)
        if self.head is not None:
            self.head.prev = n
        n.next = self.head
        self.head = n
        return self.head

    def insertAtEnd(self, x):
        if self.IsEmpty():
            return self.insertAtHead(x)
        n = Node(x)
        current = self.head
        while current.next is not None:  # type: ignore
            current = current.next  # type: ignore
        current.next = n  # type: ignore
        n.prev = current
        return self.head

    def insertNode(self, index, x):
        if index == 0:
            return self.insertAtHead(x)
        current = self.head
        current_index = 0
        while current is not None and current_index < index - 1:
            current = current.next
            current_index += 1
        # index out of bounds check
        if current is None:
            return self.head

        n = Node(x)
        n.next = current.next
        n.prev = current

        if current.next is not None:
            current.next.prev = n

        current.next = n
        return self.head

    def deleteFromStart(self):
        if self.IsEmpty():
            return False
        self.head = self.head.next  # type: ignore
        if self.head is not None:
            self.head.prev = None
        return True

    def deleteFromEnd(self):
        if self.IsEmpty():
            return False
        if self.head.next is None:  # type: ignore
            return self.deleteFromStart()
        current = self.head
        while current.next is not None:  # type: ignore
            current = current.next  # type: ignore
        current.prev.next = None  # type: ignore
        return True

    def deleteNode(self, x):
        if self.IsEmpty():
            return False
        deleted = False
        current = self.head
        while current is not None:
            if current.data == x:
                # set previous node to point to the node after current
                if current.prev:
                    current.prev.next = current.next
                else:
                    self.head = current.next  # incase it is the head we are deleting
                # set next node to point to node before current
                if current.next:
                    current.next.prev = current.prev
                # traverse
                current = current.next
                deleted = True
            else:
                current = current.next
        return deleted

    def displayList(self):
        temp = self.head
        while temp is not None:
            print(temp.data, end=" <-> ")
            temp = temp.next
        print("None")

    def reverseList(self):
        current = self.head
        temp = None
        while current is not None:
            temp = current.prev
            current.prev = current.next
            current.next = temp
            # since we have swapped next and previous we travserse through previous
            current = current.prev
        if temp is not None:
            self.head = temp.prev
        """When the while loop finishes, current has walked past the original end of the list and becomes None.
        At that exact moment, temp is left pointing to the prev pointer of the very last node processed.
        Because we swapped the pointers during the loop, that node's prev actually points to its original next (which is None),
        and its next pointer is now pointing backwards to the rest of the list."""
        return self.head
    
# helper for frontend to get clean JSON list
    def to_list(self):
        result = []
        temp = self.head
        while temp is not None:
            result.append(temp.data)
            temp = temp.next
        return result
    # another helper
    def copy(self):
            newList = DoublyLinkedList()
            for data in self:
                newList.insertAtEnd(data)
            return newList
