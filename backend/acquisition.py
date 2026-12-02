"""Strict, lossy allowlist for historical data; raw text never leaves this parser."""

import csv
import hashlib
import hmac
import io
import re
import zipfile
from datetime import datetime, timezone
from typing import get_args
from xml.etree.ElementTree import ParseError

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .analysis import Label, Owner, Priority

PRODUCTS = ("Content Server", "Extended ECM", "OTDS", "PowerDocs", "Other")
MESSAGES = {
    "FYI":"FYI: status recorded; no action required.",
    "ACTION REQUESTED":"Please validate connectivity and report the result.",
    "RESOLUTION PROPOSED":"A proposed fix is ready for validation.",
    "WAITING":"The team is still investigating.",
    "BLOCKER REMOVED":"The dependency resolved; work can resume.",
    "QUESTION":"Which validation steps have been completed?",
    "CUSTOMER RESPONSE":"Requested information has been provided.",
}
FIELDS = {"case_number","product","priority","owner","classification","timestamp","team"}
REQUIRED = FIELDS - {"timestamp","team"}


def sanitize_file(filename, content, key):
    if not content or len(content) > 1_000_000:
        raise ValueError("Provide a non-empty file under 1 MB.")
    if filename.lower().endswith(".csv"):
        rows = csv.reader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
    elif filename.lower().endswith(".xlsx"):
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                if sum(x.file_size for x in archive.infolist()) > 5_000_000 or len(archive.infolist()) > 120:
                    raise ValueError("Workbook exceeds decompressed limits.")
            book = load_workbook(io.BytesIO(content), read_only=True, data_only=True, keep_links=False)
            if len(book.sheetnames) != 1:
                raise ValueError("Use a single worksheet.")
            sheet = book.active
            if sheet.max_column is None or sheet.max_column > 32 or sheet.max_row is None or sheet.max_row > 501:
                raise ValueError("Workbook dimensions exceed limits.")
            rows = list(sheet.values)
            book.close()
        except (InvalidFileException, zipfile.BadZipFile, ParseError, KeyError) as exc:
            raise ValueError("Invalid XLSX workbook.") from exc
    else:
        raise ValueError("Only CSV and XLSX are supported.")
    rows = iter(rows)
    header = next(rows, ())
    if not REQUIRED.issubset(header) or len(set(header)) != len(header):
        raise ValueError("Missing or repeated column headings.")
    result = []
    for n, values in enumerate(rows, 2):
        if n > 501 or len(values) != len(header):
            raise ValueError("Invalid row width or more than 500 updates.")
        row = dict(zip(header, values))
        def category(field, choices):
            value = row.get(field)
            if value not in choices:
                raise ValueError(f"Row {n}: unsupported {field}.")
            return value
        ref = str(row["case_number"] or "").strip()
        if not ref or len(ref) > 100:
            raise ValueError(f"Row {n}: missing or oversized identifier.")
        number = hmac.new(key,ref.encode(),hashlib.sha256).hexdigest()[:20]
        product = category("product", PRODUCTS)
        priority = category("priority", get_args(Priority))
        owner = category("owner", get_args(Owner))
        label = category("classification", get_args(Label))
        team = category("team", get_args(Owner)) if row.get("team") else ("Customer" if label == "CUSTOMER RESPONSE" else "Other")
        stamp = str(row.get("timestamp") or "").strip()
        if stamp:
            if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:Z|[+-]\d\d:\d\d)", stamp):
                raise ValueError(f"Row {n}: use an ISO timestamp with explicit timezone.")
            stamp = datetime.fromisoformat(stamp).astimezone(timezone.utc).isoformat()
            if datetime.fromisoformat(stamp) > datetime.now(timezone.utc):
                raise ValueError(f"Row {n}: future timestamps are not supported.")
        result.append(dict(number="HIST-"+number,title=f"{product} support follow-up",product=product,priority=priority,
                           owner=owner,classification=label,team=team,timestamp=stamp,text=MESSAGES[label]))
    if not result:
        raise ValueError("No data rows.")
    return result
