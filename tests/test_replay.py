"""Task 8: replaying one principal's requests as another, with a marker oracle."""

from support import P_T1, P_T2, FixtureAdapter

from xtenant.capture import Request, load_corpus, save_corpus
from xtenant.markers import marker
from xtenant.replay import replay

BASE = "http://subject.test"
MARKER_T2 = marker("t2", "doc", 1)
REQ_VICTIM = Request(method="GET", path="/api/doc", query={"id": "1"},
                     headers={"Accept": "application/json"}, body=None,
                     principal_id=P_T2.id, resource="doc")


def test_replay_substitutes_only_the_session(httpx_mock):
    httpx_mock.add_response(status_code=403, text="")
    r = replay(REQ_VICTIM, P_T1, FixtureAdapter(), base_url=BASE, markers=[])
    assert r.request.path == REQ_VICTIM.path
    assert r.request.query == REQ_VICTIM.query


def test_replay_sends_the_attackers_session_headers(httpx_mock):
    httpx_mock.add_response(status_code=403, text="")
    replay(REQ_VICTIM, P_T1, FixtureAdapter(), base_url=BASE, markers=[])
    sent = httpx_mock.get_requests()[0]
    assert sent.headers["x-principal"] == P_T1.id


def test_leak_requires_victim_marker_not_just_200(httpx_mock):
    httpx_mock.add_response(status_code=200, text="{}")
    r = replay(REQ_VICTIM, P_T1, FixtureAdapter(), base_url=BASE, victim=P_T2)
    assert r.permitted is False and r.leaked_markers == []


def test_marker_in_body_is_a_leak(httpx_mock):
    httpx_mock.add_response(status_code=200, text='{"x":"%s"}' % MARKER_T2)
    r = replay(REQ_VICTIM, P_T1, FixtureAdapter(), base_url=BASE, victim=P_T2)
    assert r.permitted is True and MARKER_T2 in r.leaked_markers


def test_marker_present_but_error_status_is_not_a_leak(httpx_mock):
    httpx_mock.add_response(status_code=500, text=MARKER_T2)
    r = replay(REQ_VICTIM, P_T1, FixtureAdapter(), base_url=BASE, victim=P_T2)
    assert r.permitted is False


def test_result_exposes_resource_and_pair_for_the_oracle(httpx_mock):
    httpx_mock.add_response(status_code=200, text="{}")
    r = replay(REQ_VICTIM, P_T1, FixtureAdapter(), base_url=BASE, victim=P_T2)
    assert r.resource == "doc"
    assert r.pair.attacker == P_T1 and r.pair.victim == P_T2
    assert r.pair.axis == "TAC"


def test_corpus_round_trips(tmp_path):
    path = tmp_path / "corpus.json"
    save_corpus([REQ_VICTIM], path)
    assert load_corpus(path) == [REQ_VICTIM]


def test_corpus_file_is_json_and_human_readable(tmp_path):
    import json
    path = tmp_path / "corpus.json"
    save_corpus([REQ_VICTIM], path)
    assert json.loads(path.read_text())[0]["path"] == "/api/doc"


# --- whole-branch review: I9, I10 -------------------------------------------

def test_i9_replay_without_a_victim_raises_instead_of_denying_silently():
    """With no victim and no markers there is nothing to look for, so every
    result would read as 'the application denied it' -- turning a forgotten
    argument into a wall of DEFENDED verdicts."""
    import pytest
    with pytest.raises(ValueError, match="victim"):
        replay(REQ_VICTIM, P_T1, FixtureAdapter(), base_url=BASE)


def test_i9_explicit_empty_markers_are_allowed():
    """An empty marker list passed on purpose is a different statement."""
    import httpx
    transport = httpx.MockTransport(lambda request: httpx.Response(403))
    with httpx.Client(transport=transport) as client:
        r = replay(REQ_VICTIM, P_T1, FixtureAdapter(), base_url=BASE,
                   markers=[], client=client)
    assert r.permitted is False


def test_i10_sanitize_headers_keeps_content_type_and_drops_auth():
    from xtenant.capture import sanitize_headers
    kept = sanitize_headers({
        "Content-Type": "application/json", "Accept": "application/json",
        "Authorization": "Bearer secret", "Cookie": "session=secret",
        "X-Principal": "p2"}, drop=("x-principal",))
    assert kept == {"Content-Type": "application/json",
                    "Accept": "application/json"}


def test_i10_sanitize_headers_drops_every_credential_bearing_header():
    from xtenant.capture import CREDENTIAL_HEADERS, sanitize_headers
    assert "authorization" in CREDENTIAL_HEADERS
    assert sanitize_headers({h: "x" for h in CREDENTIAL_HEADERS}) == {}


# --- Module 3, Task 3.3: a corpus that never authenticated is not a corpus ---

def test_capture_rejects_a_corpus_of_login_redirects():
    """Review Focus 3: replaying login redirects yields 'the application
    denied it' for every pair -- this paper's own thesis, manufactured."""
    import pytest
    from xtenant.capture import CaptureError, summarise_capture
    with pytest.raises(CaptureError, match="authenticated"):
        summarise_capture([(302, "/login"), (302, "/login?next=/api/doc")])


def test_capture_accepts_a_corpus_with_authenticated_responses():
    from xtenant.capture import summarise_capture
    report = summarise_capture([(200, "/api/doc"), (302, "/login")])
    assert report.authenticated_responses == 1
    assert report.redirects_to_login == 1


def test_capture_rejects_an_empty_corpus():
    import pytest
    from xtenant.capture import CaptureError, summarise_capture
    with pytest.raises(CaptureError, match="no responses"):
        summarise_capture([])


def test_a_redirect_that_is_not_to_a_login_page_is_not_counted_as_one():
    from xtenant.capture import summarise_capture
    report = summarise_capture([(200, "/api/doc"), (302, "/api/doc/1")])
    assert report.redirects_to_login == 0
