from ds.linkedlist import LinkedList

class Stack:
    def __init__(self):
        self.stack = LinkedList()
        
    def is_empty(self):
        return self.stack.is_empty()

    def Push(self,data):
        self.stack.insert_at_head(data)

    def Pop(self):
        return self.stack.delete_at_head()

    def Peek(self):
        return self.stack.get_head()
    
