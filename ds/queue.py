from ds.linkedlist import LinkedList

class Queue:
    def __init__(self):
        self.queue = LinkedList()

    def Enqueue(self,data):
        self.queue.insert_at_end(data)

    def Dequeue(self):
        return self.queue.delete_at_head()

    def Peek(self):
        return self.queue.get_head()
    
    def is_empty(self):
        return self.queue.is_empty()
