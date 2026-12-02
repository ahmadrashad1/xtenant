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
    r = replay(REQ_VICTIM, P_T1, FixtureAdapter(), base_url=BASE)
    assert r.request.path == REQ_VICTIM.path
    assert r.request.query == REQ_VICTIM.query


def test_replay_sends_the_attackers_session_headers(httpx_mock):
    httpx_mock.add_response(status_code=403, text="")
    replay(REQ_VICTIM, P_T1, FixtureAdapter(), base_url=BASE)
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
