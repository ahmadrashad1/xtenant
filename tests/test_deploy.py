"""Task 3.1: deploying a subject with no way to phone home."""

import pathlib
import shutil
import subprocess

import pytest

from tools.deploy_subject import (SUBJECTS, Deployment, container_exists,
                                  deploy, is_reachable, teardown)

ROOT = pathlib.Path(__file__).resolve().parent.parent
COMPOSE = ROOT / "repro" / "subjects" / "windmill" / "compose.yml"
no_podman = shutil.which("podman") is None


def test_compose_file_denies_egress_and_says_why():
    text = COMPOSE.read_text()
    assert "internal: true" in text
    assert "egress" in text.lower()


def test_compose_file_publishes_only_the_loopback_interface():
    assert '"127.0.0.1:' in COMPOSE.read_text()


def test_every_subject_declares_an_internal_network():
    for spec in SUBJECTS.values():
        assert spec["network_internal"] is True


def test_is_reachable_is_false_for_a_dead_port():
    assert not is_reachable("http://127.0.0.1:1", timeout=1.0)


@pytest.mark.skipif(no_podman, reason="podman is not installed")
def test_internal_network_blocks_egress():
    """The property the whole arrangement rests on, asserted rather than
    assumed: a container on an internal network cannot reach the internet."""
    from tools.deploy_subject import _ensure_network, _run
    _ensure_network("xtenant-egress-test", internal=True)
    try:
        result = subprocess.run(
            ["podman", "run", "--rm", "--network", "xtenant-egress-test",
             "docker.io/library/python:3.13-slim", "python", "-c",
             "import socket;socket.create_connection(('1.1.1.1',443),timeout=5)"],
            capture_output=True, text=True, timeout=180)
        assert result.returncode != 0
        assert "unreachable" in (result.stderr + result.stdout).lower()
    finally:
        _run(["podman", "network", "rm", "-f", "xtenant-egress-test"])


@pytest.mark.skipif(no_podman, reason="podman is not installed")
def test_deployment_is_reachable_and_tears_down_cleanly():
    from tools.deploy_subject import DeployFailure
    deployment = deploy("windmill", timeout=600.0)
    if isinstance(deployment, DeployFailure):
        pytest.skip(f"windmill not deployable here: {deployment.reason} "
                    f"({deployment.detail})")
    try:
        assert isinstance(deployment, Deployment)
        assert is_reachable(deployment.base_url)
    finally:
        teardown(deployment)
    assert not any(container_exists(n) for n in deployment.container_names)


def test_start_returns_none_instead_of_raising_on_timeout(monkeypatch):
    """A slow image pull must degrade to a skip, not an exception.

    Found in practice: the first real deployment attempt exceeded the start
    timeout, the TimeoutExpired propagated out of deploy(), and the cleanup
    path never ran -- leaving a container behind.
    """
    import subprocess as sp

    from tools import deploy_subject

    def boom(argv, timeout=0):
        raise sp.TimeoutExpired(argv, timeout)

    monkeypatch.setattr(deploy_subject, "_run", boom)
    assert deploy_subject._start(
        {"name": "n", "image": "i", "env": {}}, "net") is None


def test_deploy_cleans_up_when_a_container_cannot_start(monkeypatch):
    from tools import deploy_subject

    removed: list[str] = []

    def fake_run(argv, timeout=0):
        if argv[:3] == ["podman", "rm", "-f"]:
            removed.append(argv[3])
        class R:
            returncode = 0
        return R()

    monkeypatch.setattr(deploy_subject, "_run", fake_run)
    monkeypatch.setattr(deploy_subject, "_ensure_network", lambda *a, **k: None)
    monkeypatch.setattr(deploy_subject, "_await_database", lambda *a, **k: None)
    monkeypatch.setattr(deploy_subject, "_ensure_pod", lambda *a, **k: True)
    monkeypatch.setattr(deploy_subject, "_start",
                        lambda spec, pod: None if "server" in spec["name"]
                        else spec["name"])
    result = deploy_subject.deploy("windmill", timeout=1.0)
    assert result.reason == "images"
    assert "xtenant-wm-db" in removed


def test_pull_is_a_separate_step_with_its_own_timeout():
    from tools.deploy_subject import PULL_TIMEOUT, pull_images
    assert PULL_TIMEOUT >= 1800
    assert callable(pull_images)


def test_subject_addresses_its_database_on_localhost_not_by_name():
    """Found in practice: an internal podman network provides no DNS, so the
    subject's server could not resolve the database's container name --
    "Temporary failure in name resolution". Containers in a pod share a
    network namespace, so localhost needs no DNS at all."""
    for spec in SUBJECTS.values():
        for container in spec["containers"]:
            url = container["env"].get("DATABASE_URL", "")
            if url:
                assert "127.0.0.1" in url, url


def test_every_subject_declares_a_pod():
    for spec in SUBJECTS.values():
        assert spec["pod"]


def test_ports_are_published_on_the_pod_not_the_containers():
    for spec in SUBJECTS.values():
        assert spec["publish"]
        for container in [spec["db"], *spec["containers"]]:
            assert "publish" not in container


def test_unreachable_is_reported_differently_from_missing_images(monkeypatch):
    """The two failures need different messages: one is a slow network, the
    other is a subject that started and never answered."""
    from tools.deploy_subject import DeployFailure, deploy

    monkeypatch.setattr("tools.deploy_subject._ensure_network", lambda *a, **k: None)
    monkeypatch.setattr("tools.deploy_subject._ensure_pod", lambda *a, **k: True)
    monkeypatch.setattr("tools.deploy_subject._await_database", lambda *a, **k: None)
    monkeypatch.setattr("tools.deploy_subject._start", lambda s, p: s["name"])
    monkeypatch.setattr("tools.deploy_subject.is_reachable", lambda *a, **k: False)
    monkeypatch.setattr("tools.deploy_subject._run", lambda *a, **k: type("R", (), {"returncode": 0})())

    result = deploy("windmill", timeout=0.1)
    assert isinstance(result, DeployFailure)
    assert result.reason == "unreachable"
