class Node:
    def __init__(self, data):
        self.data = data
        self.next: Node | None = None  # Explicitly tell Pylance this can be a Node or None
        
class LinkedList:
    def __init__(self):
        self.head: Node | None = None  # type: Node | None
        
    # added dunder method for easy looping through for loops
    def __iter__(self):
        current = self.head
        while current is not None:
            yield current.data
            current = current.next
     
    # replaced findNode(x) with dunder method so that Python 'in' keyword can be used to search aka if 'x' in ll       
    def __contains__(self, x):  # search for data value x in the list
        temp = self.head
        while temp is not None:
            if temp.data == x:
                return True
            temp = temp.next
        return False   
    
    def __str__(self):
        return " -> ".join(str(item) for item in self) + " -> None" 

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
        
    def delete_node(self, x) -> bool:
        deleted = False
        while self.head is not None and self.head.data == x:
            self.head = self.head.next
            deleted = True

        # initialize to head because we have already checked head
        current = self.head
        while current is not None and current.next is not None:
            if current.next.data == x:
                current.next = current.next.next  # type: ignore
                deleted = True
            else:
                current = current.next
        return deleted
