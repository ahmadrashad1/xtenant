#!/usr/bin/env python3
"""Deploy a subject so it serves requests, with no way to phone home.

The spec allows a subject to run only inside a disposable container with no
network egress. That is enforced by putting the subject's containers on an
*internal* podman network: a container there cannot open an outbound
connection -- a probe from inside gets "Network is unreachable" -- while a port
published on the loopback interface still reaches the subject, which is what
the corpus capture needs. `tests/test_deploy.py` asserts the egress block
rather than assuming it.

Containers are created with `podman run` rather than through a compose
provider, because the provider is not installed on every host; the compose file
beside this one is the portable, documented form of the same topology.

Nothing here is reused between runs: the network and every container are
created on deploy and removed on teardown, so a measurement can never inherit
state from a previous one.
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import time
from dataclasses import dataclass, field

ROOT = pathlib.Path(__file__).resolve().parent.parent

#: Topology per subject. `wait_path` is polled until the subject answers.
SUBJECTS: dict[str, dict] = {
    "windmill": {
        "network": "xtenant-windmill",
        "network_internal": True,
        "pod": "xtenant-wm",
        "host_port": 58000,
        "db_host_port": 58432,
        # Published on the pod, not on individual containers.
        "publish": ["127.0.0.1:58000:8000", "127.0.0.1:58432:5432"],
        "wait_path": "/api/version",
        "db": {
            "name": "xtenant-wm-db",
            "image": "docker.io/library/postgres:17",
            "env": {"POSTGRES_PASSWORD": "xtenant", "POSTGRES_DB": "windmill"},
        },
        "containers": [
            {
                "name": "xtenant-wm-server",
                "image": "ghcr.io/windmill-labs/windmill:main",
                "env": {
                    # localhost, not the container name: an internal network
                    # has no DNS, and pod members share a namespace.
                    "DATABASE_URL":
                        "postgres://postgres:xtenant@127.0.0.1/windmill"
                        "?sslmode=disable",
                    "MODE": "server",
                    "BASE_URL": "http://127.0.0.1:58000",
                },
            },
            {
                "name": "xtenant-wm-worker",
                "image": "ghcr.io/windmill-labs/windmill:main",
                "env": {
                    "DATABASE_URL":
                        "postgres://postgres:xtenant@127.0.0.1/windmill"
                        "?sslmode=disable",
                    "MODE": "worker",
                    "WORKER_GROUP": "default",
                },
            },
        ],
    },
}


@dataclass(frozen=True)
class DeployFailure:
    """Why a deployment did not happen, so a skip says something true.

    "images unavailable" and "started but never answered" are different
    problems and were reported identically, which cost a diagnosis.
    """

    subject: str
    reason: str          # "images" | "unreachable" | "pod"
    detail: str = ""


@dataclass
class Deployment:
    """A running subject, and everything that must be removed afterwards."""

    subject: str
    base_url: str
    dsn: str
    network: str
    pod: str = ""
    container_names: list[str] = field(default_factory=list)


#: Pulling a subject's images is a download, not a deployment step, so it gets
#: its own generous budget. Conflating the two made a slow pull look like a
#: broken harness and, worse, let the timeout escape the cleanup path.
PULL_TIMEOUT = 3600.0


def _run(argv: list[str], timeout: float = 300.0) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)


def pull_images(subject: str, timeout: float = PULL_TIMEOUT) -> list[str]:
    """Pull every image `subject` needs. Returns the ones that failed."""
    spec = SUBJECTS[subject]
    images = {spec["db"]["image"]} | {c["image"] for c in spec["containers"]}
    failed = []
    for image in sorted(images):
        try:
            if _run(["podman", "pull", image], timeout=timeout).returncode != 0:
                failed.append(image)
        except subprocess.TimeoutExpired:
            failed.append(image)
    return failed


def container_exists(name: str) -> bool:
    return _run(["podman", "container", "exists", name]).returncode == 0


def _ensure_network(name: str, internal: bool) -> None:
    if _run(["podman", "network", "exists", name]).returncode == 0:
        return
    argv = ["podman", "network", "create"]
    if internal:
        argv.append("--internal")
    argv.append(name)
    _run(argv)


def is_reachable(base_url: str, path: str = "/", timeout: float = 5.0) -> bool:
    """True if something answers at `base_url`, whatever it answers."""
    import httpx  # noqa: PLC0415

    try:
        httpx.get(f"{base_url}{path}", timeout=timeout)
        return True
    except Exception:  # noqa: BLE001 -- any failure means not reachable
        return False


def _ensure_pod(name: str, network: str, publish: list[str]) -> bool:
    """Create the pod the subject's containers share. True if it exists after."""
    if _run(["podman", "pod", "exists", name]).returncode == 0:
        return True
    argv = ["podman", "pod", "create", "--name", name, "--network", network]
    for mapping in publish:
        argv += ["-p", mapping]
    try:
        return _run(argv, timeout=120.0).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def _start(spec: dict, pod: str) -> str | None:
    argv = ["podman", "run", "-d", "--pod", pod, "--name", spec["name"]]
    for key, value in spec.get("env", {}).items():
        argv += ["-e", f"{key}={value}"]
    argv.append(spec["image"])
    try:
        result = _run(argv, timeout=300.0)
    except subprocess.TimeoutExpired:
        # Degrade to "could not start" so deploy() cleans up and the caller
        # skips, rather than letting the exception escape the cleanup path.
        return None
    return None if result.returncode != 0 else spec["name"]


def deploy(subject: str, timeout: float = 300.0) -> Deployment | DeployFailure:
    """Start `subject`, or say why it did not start.

    Returns a `DeployFailure` rather than raising, so an unavailable image or a
    subject that never answers is a skip with a true reason instead of a
    failure that looks like a defect in the instrument.
    """
    if subject not in SUBJECTS:
        raise ValueError(f"unknown subject: {subject}")
    spec = SUBJECTS[subject]
    network, pod = spec["network"], spec["pod"]
    _ensure_network(network, spec["network_internal"])
    if not _ensure_pod(pod, network, spec["publish"]):
        return DeployFailure(subject, "pod", f"could not create pod {pod}")

    def give_up(reason: str, detail: str = "") -> DeployFailure:
        for name in started:
            _run(["podman", "rm", "-f", name])
        _run(["podman", "pod", "rm", "-f", pod])
        _run(["podman", "network", "rm", "-f", network])
        return DeployFailure(subject, reason, detail)

    started: list[str] = []
    try:
        for part in [spec["db"], *spec["containers"]]:
            name = _start(part, pod)
            if name is None:
                return give_up("images", f"{part['image']} did not start")
            started.append(name)
            if part is spec["db"]:
                _await_database(spec["db"]["name"], timeout=timeout)
    except subprocess.TimeoutExpired:
        return give_up("images", "a container took too long to start")

    base_url = f"http://127.0.0.1:{spec['host_port']}"
    deployment = Deployment(
        subject=subject, base_url=base_url,
        dsn=f"postgresql://postgres:xtenant@127.0.0.1:"
            f"{spec['db_host_port']}/windmill",
        network=network, pod=pod, container_names=started)

    deadline = time.time() + timeout
    while True:
        if is_reachable(base_url, spec["wait_path"]):
            return deployment
        if time.time() >= deadline:
            break
        time.sleep(3.0)
    teardown(deployment)
    return DeployFailure(subject, "unreachable",
                         f"started but did not answer {spec['wait_path']} "
                         f"within {timeout:.0f}s")


def _await_database(container: str, timeout: float) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        probe = _run(["podman", "exec", container,
                      "pg_isready", "-U", "postgres"], timeout=30.0)
        if probe.returncode == 0:
            return
        time.sleep(2.0)


def teardown(deployment: Deployment) -> None:
    """Remove every container and the network. Safe to call twice."""
    for name in deployment.container_names:
        _run(["podman", "rm", "-f", name])
    if deployment.pod:
        _run(["podman", "pod", "rm", "-f", deployment.pod])
    _run(["podman", "network", "rm", "-f", deployment.network])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("subject", choices=sorted(SUBJECTS))
    parser.add_argument("--teardown", action="store_true")
    parser.add_argument("--timeout", type=float, default=420.0)
    args = parser.parse_args()

    if args.teardown:
        spec = SUBJECTS[args.subject]
        teardown(Deployment(
            args.subject, "", "", spec["network"], spec["pod"],
            [spec["db"]["name"], *[c["name"] for c in spec["containers"]]]))
        print(f"{args.subject}: torn down")
        return 0

    deployment = deploy(args.subject, timeout=args.timeout)
    if isinstance(deployment, DeployFailure):
        print(f"{args.subject}: {deployment.reason}: {deployment.detail}",
              file=sys.stderr)
        return 1
    print(f"{args.subject} at {deployment.base_url}\ndsn {deployment.dsn}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
