"""No-network guard for every app/ test: any outbound socket connect raises."""
import socket


class _NoNetwork(socket.socket):
    def connect(self, *a, **k):
        raise OSError("network disabled in tests")

    def connect_ex(self, *a, **k):
        raise OSError("network disabled in tests")


socket.socket = _NoNetwork
socket.create_connection = lambda *a, **k: (_ for _ in ()).throw(OSError("network disabled in tests"))
