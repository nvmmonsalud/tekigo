"""Electronic documents and acknowledged delivery to configured recipient mailboxes."""
import copy
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from . import core


def identifier(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("a non-empty identifier is required")
    return value


def yen(value):
    if type(value) is not int or value <= 0:
        raise ValueError("expected a positive amount in whole yen")
    return value


def day(value):
    return core.to_date(value).isoformat()


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def fingerprint(value):
    return hashlib.sha256(encode(value).encode("utf-8")).hexdigest()


class Mailbox:
    """Recipient-side storage. The host provisions the address and database, outside request data."""

    def __init__(self, address, path):
        self.address = identifier(address)
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS inbox (address TEXT, digest TEXT, payload TEXT NOT NULL,"
                       " PRIMARY KEY(address, digest))")

    def receive(self, packet):
        if packet["destination"] != self.address:
            raise ValueError("wrong destination")
        digest = fingerprint(packet)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR IGNORE INTO inbox VALUES (?, ?, ?)", (self.address, digest, encode(packet)))
        return {"destination": self.address, "digest": digest}

    def read(self, digest):
        with closing(sqlite3.connect(self.path)) as db:
            stored = db.execute("SELECT payload FROM inbox WHERE address=? AND digest=?",
                                (self.address, digest)).fetchone()
        if not stored:
            raise KeyError(digest)
        return json.loads(stored[0])


class Correspondence:
    def __init__(self, mailboxes):
        self.mailboxes = dict(mailboxes or {})

    def document(self, kind, subject, destination, title, fields, deliver=False):
        if type(deliver) is not bool:
            raise ValueError("deliver must be a boolean")
        packet = {"kind": kind, "subject": identifier(subject), "destination": identifier(destination),
                  "title": title, "fields": copy.deepcopy(fields)}
        if deliver:
            return self.deliver(packet)
        return packet

    def deliver(self, packet):
        destination = packet["destination"]
        if destination not in self.mailboxes:
            raise ValueError("no receiver configured for the document destination")
        digest = fingerprint(packet)
        try:
            receipt = self.mailboxes[destination].receive(copy.deepcopy(packet))
        except (OSError, sqlite3.Error) as exc:
            raise ValueError("destination could not accept the document") from exc
        if receipt != {"destination": destination, "digest": digest}:
            raise ValueError("destination did not acknowledge this document")
        return dict(packet, receipt=receipt)


class TrackedPost:
    """Submit a print job and reconcile carrier events from an operator-provisioned, read-only receipt directory.

    The dispatch acknowledgement belongs to the print service. Delivery requires a carrier record for the
    same content digest and addressee. Requests cannot choose the directory or supply a delivery event.
    """

    def __init__(self, mail, receipt_directory=None):
        self.mail = mail
        self.directory = Path(receipt_directory) if receipt_directory is not None else None

    def send(self, receipt, recipient, notice):
        job = self.mail.document("registered_post", receipt, "agency/print", "決定通知書の郵送",
                                 {"addressee": recipient, "notice": notice}, True)
        digest = job["receipt"]["digest"]
        result = {"status": "awaiting_delivery", "dispatch_id": digest, "addressee": recipient,
                  "decision": notice["審査結果"]}
        if self.directory is None:
            return result
        try:
            event = json.loads((self.directory / (digest + ".json")).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return result
        except OSError as exc:
            raise ValueError("carrier receipt unavailable") from exc
        if not isinstance(event, dict) or (event.get("dispatch_id"), event.get("addressee")) != (digest, recipient):
            raise ValueError("carrier event does not match the dispatched notice")
        if event.get("status") == "delivered":
            delivered = day(event["delivered_on"])
            if delivered < notice["発行年月日"]:
                raise ValueError("delivery precedes notice issue")
            result.update(status="delivered", delivered_on=delivered, tracking=identifier(event["tracking"]))
        return result
