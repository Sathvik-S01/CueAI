"""Offline contract probe only. No browser, network, cookies, or database access."""

import csv
import io
from dataclasses import dataclass

from bs4 import BeautifulSoup

from backend.acquisition import sanitize_file
from backend.case_links import case_link


@dataclass(frozen=True)
class Selectors:
    identity: str = "[aria-label='Signed-in account ID']"
    table: str = "table[aria-label='My active cases']"
    row: str = ":scope > tbody > tr"
    cell: str = ":scope > td[data-field]"


def visible(node):
    for ancestor in [node,*node.parents]:
        style = (ancestor.get("style") or "").lower().replace(" ","")
        if ancestor.has_attr("hidden") or ancestor.get("aria-hidden")=="true" or "display:none" in style or "visibility:hidden" in style:
            return False
    return True


def scoped_text(nodes):
    if len(nodes)!=1 or not visible(nodes[0]) or nodes[0].find(True):
        raise ValueError("Missing or ambiguous case scope; extraction stopped.")
    value = nodes[0].get_text(strip=True)
    if not value:
        raise ValueError("Empty case scope; extraction stopped.")
    return value


def extract_fixture(html: str, key, *, authenticated_user_id, approved_origin="", limit=100, selectors=Selectors()):
    """Parse supplied text only. Record URLs are locators, not fetch or navigation targets."""
    if not isinstance(html,str):
        raise ValueError("Provide decoded snapshot text, not a stream or browser handle.")
    if not isinstance(authenticated_user_id,str) or not authenticated_user_id.strip():
        raise ValueError("A verified signed-in account is required.")
    if not 1 <= limit <= 500 or len(html)>1_000_000:
        raise ValueError("Invalid fixture limits.")
    soup = BeautifulSoup(html,"html.parser")
    if scoped_text(soup.select(selectors.identity)) != authenticated_user_id:
        raise ValueError("Signed-in account mismatch; extraction stopped.")
    tables = [t for t in soup.select(selectors.table) if visible(t)]
    if len(tables)!=1:
        raise ValueError("Expected one recognizable case list; extraction stopped.")
    if not tables[0].select_one(":scope > tbody"):
        raise ValueError("Unrecognized case list structure; extraction stopped.")
    fields = ("case_number","product","priority","owner","classification","timestamp","team")
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output,fieldnames=fields)
    writer.writeheader()
    links = []
    for row in tables[0].select(selectors.row):
        if not visible(row):
            continue
        assignee = scoped_text(row.select(":scope > td[data-field='assigned_to_id']"))
        status = scoped_text(row.select(":scope > td[data-field='status']"))
        if assignee != authenticated_user_id or status != "Active":
            continue
        values = {}
        link = None
        for cell in row.select(selectors.cell):
            field = cell.get("data-field")
            if field not in fields or not visible(cell):
                continue
            anchor = cell.find("a",recursive=False) if field=="case_number" else None
            if field in values or (cell.find(True) and not anchor):
                raise ValueError("Ambiguous cell structure; extraction stopped.")
            if anchor:
                if len(cell.find_all(True))!=1 or not visible(anchor) or anchor.get_text(strip=True)!=cell.get_text(strip=True):
                    raise ValueError("Ambiguous case-number link; extraction stopped.")
                link = case_link(anchor.get("href"), approved_origin)
            values[field] = cell.get_text(strip=True)
        if set(values)!=set(fields):
            raise ValueError("Missing or hidden required field; extraction stopped.")
        writer.writerow(values)
        links.append(link)
        if len(links)==limit:
            break
    if not links:
        return []
    records = sanitize_file("fixture.csv",output.getvalue().encode(),key)
    for record,link in zip(records,links,strict=True):
        record["servicenow_url"] = link
    return list({tuple(row.items()):row for row in records}.values())
