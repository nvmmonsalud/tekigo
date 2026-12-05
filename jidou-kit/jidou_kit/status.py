"""5.2 現況届受付: in-memory synthetic status declarations, with no benefit approval.

Online and punch inputs are structured JSON rows with exactly ``受付番号``, ``受付日``
and ``application``. The application is {household, submitted}, using the core's
synthetic household shape. This is a local adapter shape, not a claim about a
real online export. Receipt numbers follow SYN + YYYYMMDD + a four-digit nonzero sequence.
``filing_required`` is trusted staff-supplied recipient metadata, never a field
in an applicant's row. Exempt imports stay pending until staff explicitly decide.
Punch batches are atomic: any error prevents every row from being imported.
There is no barcode reader, database, external service or approval operation.
"""
import copy
import json
import re

from . import core


class _Invalid(ValueError):
    def __init__(self, field, code):
        self.field, self.code = field, code
        super().__init__(field + ": " + code)


def _date(value, field):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise _Invalid(field, "invalid_date")
    try:
        return core.to_date(value).isoformat()
    except ValueError:
        raise _Invalid(field, "invalid_date")


def _receipt(value):
    if not isinstance(value, str) or not re.fullmatch(r"SYN[0-9]{12}", value):
        raise _Invalid("受付番号", "invalid_numbering")
    try:
        _date(value[3:7] + "-" + value[7:9] + "-" + value[9:11], "受付番号")
    except ValueError:
        raise _Invalid("受付番号", "invalid_numbering")
    if value[-4:] == "0000":
        raise _Invalid("受付番号", "invalid_numbering")
    return value


def _object(value, allowed, required, field):
    if not isinstance(value, dict) or not required <= value.keys() or value.keys() - allowed:
        raise _Invalid(field, "invalid_fields")


def _bool(value, field):
    if type(value) is not bool:
        raise _Invalid(field, "expected_boolean")


def _identifier(value, field):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", value):
        raise _Invalid(field, "invalid_synthetic_id")


def _application(value):
    _object(value, {"household", "submitted"}, {"household", "submitted"}, "application")
    h = value["household"]
    _object(h, {"id", "children", "income", "dependents", "elderly_dependents", "claimant"},
            {"id", "children"}, "household")
    _identifier(h["id"], "household.id")
    if not isinstance(h["children"], list):
        raise _Invalid("children", "expected_list")
    seen = set()
    for child in h["children"]:
        _object(child, {"id", "birth_date", "in_care", "supported"}, {"id", "birth_date"}, "child")
        _identifier(child["id"], "child.id")
        _date(child["birth_date"], "child.birth_date")
        if child["id"] in seen:
            raise _Invalid("child.id", "duplicate")
        seen.add(child["id"])
        for key in ("in_care", "supported"):
            if key in child:
                _bool(child[key], key)
    for key in ("dependents", "elderly_dependents"):
        if key in h and (type(h[key]) is not int or h[key] < 0):
            raise _Invalid(key, "expected_nonnegative_integer")
    income = h.get("income", {})
    if (not isinstance(income, dict) or any(not isinstance(y, str) or not re.fullmatch(r"[0-9]{4}", y)
                                           or type(v) is not int for y, v in income.items())):
        raise _Invalid("income", "invalid_year_amounts")
    claimant = h.get("claimant", {})
    _object(claimant, {"employee", "jan1_resident_here"}, set(), "claimant")
    if "employee" in claimant:
        _bool(claimant["employee"], "employee")
    residency = claimant.get("jan1_resident_here", {})
    if (not isinstance(residency, dict) or any(not isinstance(y, str) or not re.fullmatch(r"[0-9]{4}", y)
                                              or type(v) is not bool for y, v in residency.items())):
        raise _Invalid("jan1_resident_here", "invalid_year_booleans")
    submitted = value["submitted"]
    if (not isinstance(submitted, list) or any(not isinstance(t, str) or
            not re.fullmatch(r"[a-z][a-z0-9_]*", t) for t in submitted)):
        raise _Invalid("submitted", "invalid_document_types")
    if len(set(submitted)) != len(submitted):
        raise _Invalid("submitted", "duplicate")
    return copy.deepcopy(value)


def _row(value):
    _object(value, {"受付番号", "受付日", "application"}, {"受付番号", "受付日", "application"}, "row")
    return {"受付番号": _receipt(value["受付番号"]), "受付日": _date(value["受付日"], "受付日"),
            "application": _application(value["application"])}


class StatusLedger:
    """Isolated receipt records and unapplied exempt-recipient import proposals."""

    def __init__(self):
        self._records = {}
        self._pending = {}

    def _unused(self, receipt_no):
        if receipt_no in self._records or receipt_no in self._pending:
            raise _Invalid("受付番号", "duplicate")

    def _store(self, row, source):
        record = dict(copy.deepcopy(row), source=source, status="受付完了")
        self._records[row["受付番号"]] = record
        return copy.deepcopy(record)

    # 機能ID: 0270273
    def register(self, receipt_no, received_on, application):
        row = _row({"受付番号": receipt_no, "受付日": received_on, "application": application})
        self._unused(receipt_no)
        return self._store(row, "manual")

    # 機能ID: 0270273
    def get(self, receipt_no):
        return copy.deepcopy(self._records[receipt_no])

    # 機能ID: 0270273
    def update(self, receipt_no, changes):
        old = self._records[receipt_no]
        _object(changes, {"受付日", "application"}, set(), "changes")
        row = _row({"受付番号": receipt_no, "受付日": changes.get("受付日", old["受付日"]),
                    "application": changes.get("application", old["application"])})
        return self._store(row, old["source"])

    # 機能ID: 0270273
    def delete(self, receipt_no):
        del self._records[receipt_no]

    # 機能ID: 0270277
    def amend(self, receipt_no, changes):
        """Correct declaration content or receipt date even after 受付完了."""
        return self.update(receipt_no, changes)

    def _import(self, row, source, filing_required):
        _bool(filing_required, "filing_required")
        self._unused(row["受付番号"])
        if filing_required:
            return {"state": "imported", "record": self._store(row, source), "warning": None}
        proposal = {"state": "pending_decision", "row": copy.deepcopy(row), "source": source,
                    "warning": "現況届提出不要: 内容を反映するか自治体職員が判断してください。"}
        self._pending[row["受付番号"]] = proposal
        return copy.deepcopy(proposal)

    # 機能ID: 0270275
    # 機能ID: 0270276
    def import_online(self, envelope, filing_required=True):
        """Receive one local synthetic online status row; exempt contents remain unapplied."""
        return self._import(_row(envelope), "online", filing_required)

    # 機能ID: 0270276
    def decide_import(self, receipt_no, reflect):
        """An explicit staff boolean reflects or discards an exempt recipient's proposal."""
        _bool(reflect, "reflect")
        proposal = self._pending[receipt_no]
        if reflect:
            record = self._store(proposal["row"], proposal["source"])
            result = {"state": "imported", "record": record, "warning": proposal["warning"]}
        else:
            result = {"state": "discarded", "受付番号": receipt_no, "warning": proposal["warning"]}
        del self._pending[receipt_no]
        return result

    # 機能ID: 0270278
    def check_punch(self, rows):
        """Check row shapes, numbering and duplicate receipt/document/child entries; never mutate."""
        if not isinstance(rows, list):
            return [{"row": 0, "field": "batch", "code": "expected_list"}]
        errors, seen = [], set()
        for index, value in enumerate(rows, 1):
            try:
                row = _row(value)
                receipt = row["受付番号"]
                self._unused(receipt)
                if receipt in seen:
                    raise _Invalid("受付番号", "duplicate")
                seen.add(receipt)
            except _Invalid as exc:
                errors.append({"row": index, "field": exc.field, "code": exc.code})
        return errors

    # 機能ID: 0270274
    # 機能ID: 0270276
    def import_punch(self, rows, filing_required=True):
        """Import JSON punch rows atomically; no raw punch files or barcode scanner is claimed."""
        _bool(filing_required, "filing_required")
        errors = self.check_punch(rows)
        if errors:
            return {"results": [], "errors": errors}
        return {"results": [self._import(_row(row), "punch", filing_required) for row in rows], "errors": []}

    # 機能ID: 0270279
    def export_errors(self, rows):
        """A machine-readable JSON error list, using row numbers without echoing submitted contents."""
        return json.dumps(self.check_punch(rows), ensure_ascii=False, sort_keys=True)
