import io
from pathlib import Path

import openpyxl
import pytest

from .acquisition import sanitize_file
from .patterns import synthesize
from scraper.fixture import extract_fixture


HEADER = "case_number,product,priority,owner,classification,team,customer_notes"
ROW = "PRIVATE-123,OTDS,P2,GTS,WAITING,GTS,Jane at host.private.example"
KEY = b"fixture-derived-only"
FIXTURE = (Path(__file__).parents[1]/"scraper"/"sample.html").read_text()


def extract(html,**kwargs):
    return extract_fixture(html,KEY,authenticated_user_id="fixture-user-01",approved_origin="https://fixture.example",**kwargs)


@pytest.mark.parametrize("ext",["csv","xlsx"])
def test_import_discards_free_text_before_review(ext):
    if ext=="csv":
        content = (HEADER+"\n"+ROW).encode()
    else:
        book = openpyxl.Workbook()
        book.active.append(HEADER.split(","))
        book.active.append(ROW.split(","))
        file = io.BytesIO()
        book.save(file)
        content = file.getvalue()
    result = sanitize_file("file."+ext,content,KEY)
    assert result[0]["number"].startswith("HIST-")
    assert all(v not in str(result) for v in ("PRIVATE-123","Jane","host.private.example"))
    assert result[0]["owner"]=="GTS" and result[0]["timestamp"]==""


def test_unknown_category_is_not_free_text():
    with pytest.raises(ValueError,match="unsupported product"):
        sanitize_file("test.csv",(HEADER+"\n"+ROW.replace("OTDS","secret")).encode(),KEY)


def test_fixture_fails_closed_and_deduplicates():
    repeat = FIXTURE.split("<tbody>")[1].split("</tbody>")[0]
    assert len(extract(FIXTURE.replace("</tbody>",repeat+"</tbody>")))==1
    for changed in (FIXTURE.replace('data-field="owner"','hidden data-field="owner"'),
                    FIXTURE.replace("My active cases","All cases"),
                    FIXTURE.replace("fixture-user-01","different-account",1),
                    FIXTURE.replace('data-field="status"','hidden data-field="status"'),
                    FIXTURE.replace('data-field="assigned_to_id"','data-field="display_name"'),
                    FIXTURE.replace('data-field="priority"','data-field="assigned_to_id"')):
        with pytest.raises(ValueError):
            extract(changed)


def test_fixture_checks_scope_before_reading_any_case_payload():
    row = FIXTURE.split("<tbody>")[1].split("</tbody>")[0]
    invalid_payload = row.replace(">OTDS<","><b>unapproved field</b><")
    excluded = (invalid_payload.replace(">fixture-user-01<",">fixture-user-02<") +
                invalid_payload.replace(">Active<",">Resolved<") +
                invalid_payload.replace(">Active<",">Unknown<"))
    assert extract(FIXTURE.replace(row,excluded))==[]
    assert extract(FIXTURE.replace(row,excluded+row),limit=1)==extract(FIXTURE)
    assert "fixture-user" not in str(extract(FIXTURE))


def test_extractor_rejects_streams_without_reading_them():
    stream = io.StringIO(FIXTURE)
    with pytest.raises(ValueError,match="decoded snapshot text"):
        extract(stream)
    assert stream.tell()==0


def test_link_is_taken_from_visible_in_scope_case_number_only():
    path = "/sn_customerservice_case.do?sys_id="+"0"*30+"23"
    clean = "https://fixture.example"+path
    for href in (clean,path,path+"&amp;sysparm_query=private#fragment"):
        assert extract(FIXTURE.replace(path,href))[0]["servicenow_url"]==clean
    plain = FIXTURE.replace(f'<a href="{path}">FIXTURE-23</a>',"FIXTURE-23")
    assert extract(plain)[0]["servicenow_url"] is None
    for href in ("https://another.example"+path,"//another.example"+path,"javascript:void(0)",
                 "/logout.do","https://user@fixture.example"+path,path+"&amp;sys_id="+"1"*32):
        with pytest.raises(ValueError):
            extract(FIXTURE.replace(path,href))
    with pytest.raises(ValueError):
        extract(FIXTURE.replace("<a href=","<a hidden href="))


def test_synthetic_pattern_preserves_handoffs_not_identifiers_or_times():
    rows = [{"number":"HIST-test","timestamp":"2025-03-01T10:00:00Z","owner":"GTS","classification":"WAITING","team":"GTS"},
            {"number":"HIST-test","timestamp":"2025-03-02T10:00:00Z","owner":"Support","classification":"ACTION REQUESTED","team":"GTS"}]
    samples = synthesize(rows,7)
    assert [r["owner"] for r in samples]==["GTS","Support"]
    assert samples[0]["timestamp"]<samples[1]["timestamp"]
    assert "HIST-test" not in str(samples) and "2025-03" not in str(samples)
