import threading
import socket
import time

class Observer:
    def update(self, message: str, exception: bool = False):
        pass

class Observable:
    def __init__(self):
        self.observers = []

    def add_observer(self, observer):
        self.observers.append(observer)

    def remove_observer(self, observer):
        self.observers.remove(observer)

    def notify_observers(self, message, exception):
        for observer in self.observers:
            observer.update(message, exception)

class SocketClient(threading.Thread):
    def __init__(self, host, port, observable):
        super().__init__()
        self.host = host
        self.port = port
        self.observable = observable
        self.running = False
        self.client_socket = None

    def run(self):
        try:
            self.client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

            # Set a timeout for the connection attempt (e.g., 5 seconds)
            # This prevents your program from hanging indefinitely if the server is down.
            self.client_socket.settimeout(5) 

            # test the connection of give me the error
            self.client_socket.connect((self.host, self.port))

            self.running = True
            while self.running:
                data = self.client_socket.recv(1024).decode('utf-8')
                if not data:
                    break
                self.observable.notify_observers(data)
        except ConnectionRefusedError:
            # print("Connection refused. Server not available.")
            self.running = False
            self.observable.notify_observers("Connection refused. Server not available.", True)
        except Exception as e:
            self.running = False
            # print(f"Socket error: {e}")
            self.observable.notify_observers(f"Socket error: {e}", True)
        finally:
            self.stop()

    def send_data(self, data):
        if self.client_socket:
            self.client_socket.send(data.encode('utf-8'))

    def stop(self):
        self.running = False
        if self.client_socket:
            self.client_socket.close()

    def getpeername(self):
        if not self.client_socket or not self.running:
            return None
        tuple_as_string = ', '.join(str(item) for item in self.client_socket.getpeername())
        return tuple_as_string