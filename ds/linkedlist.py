class Node:
    def __init__(self, data):
        self.data = data
        self.next: Node | None = None  # Explicitly tell Pylance this can be a Node or None
        
class LinkedList:
    def __init__(self):
        self.head: Node | None = None  # type: Node | None

    def is_empty(self):
        return self.head is None

    def get_head(self):
        return self.head.data if self.head else None
        
    def insert_at_head(self,x):
        node = Node(x)
        if self.is_empty():
            self.head = node
        else:
            node.next = self.head
            self.head = node
            
    def insert_at_end(self,x):
        node = Node(x)
        if self.is_empty():
            self.head = node
            return
        current = self.head
        while current.next is not None: # type: ignore
            current = current.next # type: ignore
        current.next = node         # type: ignore

    # made this function also return head for POP functions
    def delete_at_head(self) :
        # no delete word?
        if self.is_empty():
            return None
        temp = self.head
        self.head = self.head.next # type: ignore
        return temp.data # type: ignore # Return the data payload
    
    def delete_at_end(self):
        if self.is_empty():
            return None
        
        if self.head.next is not None: #type: ignore
            current = self.head
            while current.next.next is not None:#type: ignore
                current = current.next #type: ignore
            # Sever the last node
            temp = current.next.data #type: ignore
            current.next = None #type: ignore
            return temp #type: ignore
            
        else:
            return self.delete_at_head()
