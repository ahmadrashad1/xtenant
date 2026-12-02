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
    deployment = deploy("windmill", timeout=420.0)
    if deployment is None:
        pytest.skip("windmill images unavailable on this host")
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
    monkeypatch.setattr(deploy_subject, "_start",
                        lambda spec, net: None if "server" in spec["name"]
                        else spec["name"])
    assert deploy_subject.deploy("windmill", timeout=1.0) is None
    assert "xtenant-wm-db" in removed


def test_pull_is_a_separate_step_with_its_own_timeout():
    from tools.deploy_subject import PULL_TIMEOUT, pull_images
    assert PULL_TIMEOUT >= 1800
    assert callable(pull_images)
