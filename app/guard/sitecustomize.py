"""Offline subprocess guard. Keep socket a class so importing ssl still works.

This prevents accidental Python socket access; it is not an OS security sandbox.
"""
import socket


class NoNetwork(socket.socket):
    def connect(self, *args, **kwargs):
        raise OSError("network disabled by Tekigo prover")

    def connect_ex(self, *args, **kwargs):
        raise OSError("network disabled by Tekigo prover")

    def sendto(self, *args, **kwargs):
        raise OSError("network disabled by Tekigo prover")


def denied(*args, **kwargs):
    raise OSError("network disabled by Tekigo prover")


socket.socket = NoNetwork
socket.create_connection = denied
socket.getaddrinfo = denied
