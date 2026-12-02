"""Keep only the record locator, never list context, credentials or session parameters."""

import os
import re
from urllib.parse import parse_qs, urljoin, urlsplit


def instance_origin():
    return os.environ.get("CUEAI_SERVICENOW_ORIGIN", "").rstrip("/").lower()


def case_link(href, origin):
    if not re.fullmatch(r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)+", origin):
        raise ValueError("Configure the approved HTTPS ServiceNow origin.")
    if not href or len(href)>4096 or not href.isascii() or any(ord(c)<=32 or ord(c)==127 or c=="\\" for c in href):
        raise ValueError("Invalid case link.")
    parts = urlsplit(urljoin(origin+"/", href))
    if f"{parts.scheme}://{parts.netloc.lower()}" != origin:
        raise ValueError("Case link outside the approved instance.")
    if parts.path=="/sn_customerservice_case.do":
        ids = parse_qs(parts.query,keep_blank_values=True).get("sys_id", [])
        if len(ids)==1 and re.fullmatch(r"[a-fA-F0-9]{32}", ids[0]):
            return f"{origin}{parts.path}?sys_id={ids[0].lower()}"
    if re.fullmatch(r"/now/(?:workspace|cwf)/[a-z0-9_-]+/record/sn_customerservice_case/[0-9a-fA-F]{32}",parts.path):
        return origin+parts.path
    raise ValueError("Expected a direct ServiceNow case-record link.")
