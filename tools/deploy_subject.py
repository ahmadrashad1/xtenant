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
        "host_port": 58000,
        "wait_path": "/api/version",
        "db": {
            "name": "xtenant-wm-db",
            "image": "docker.io/library/postgres:17",
            "env": {"POSTGRES_PASSWORD": "xtenant", "POSTGRES_DB": "windmill"},
            "publish": "127.0.0.1:58432:5432",
        },
        "containers": [
            {
                "name": "xtenant-wm-server",
                "image": "ghcr.io/windmill-labs/windmill:main",
                "env": {
                    "DATABASE_URL":
                        "postgres://postgres:xtenant@xtenant-wm-db/windmill"
                        "?sslmode=disable",
                    "MODE": "server",
                    "BASE_URL": "http://127.0.0.1:58000",
                },
                "publish": "127.0.0.1:58000:8000",
            },
            {
                "name": "xtenant-wm-worker",
                "image": "ghcr.io/windmill-labs/windmill:main",
                "env": {
                    "DATABASE_URL":
                        "postgres://postgres:xtenant@xtenant-wm-db/windmill"
                        "?sslmode=disable",
                    "MODE": "worker",
                    "WORKER_GROUP": "default",
                },
            },
        ],
    },
}


@dataclass
class Deployment:
    """A running subject, and everything that must be removed afterwards."""

    subject: str
    base_url: str
    dsn: str
    network: str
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


def _start(spec: dict, network: str) -> str | None:
    argv = ["podman", "run", "-d", "--name", spec["name"],
            "--network", network]
    if spec.get("publish"):
        argv += ["-p", spec["publish"]]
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


def deploy(subject: str, timeout: float = 300.0) -> Deployment | None:
    """Start `subject`. Returns None when its images are unavailable.

    Returning None rather than raising keeps an unavailable image a skip in the
    test suite and a clear message on the command line, instead of a failure
    that looks like a defect in the instrument.
    """
    if subject not in SUBJECTS:
        raise ValueError(f"unknown subject: {subject}")
    spec = SUBJECTS[subject]
    network = spec["network"]
    _ensure_network(network, spec["network_internal"])

    started: list[str] = []
    try:
        for part in [spec["db"], *spec["containers"]]:
            name = _start(part, network)
            if name is None:
                for existing in started:
                    _run(["podman", "rm", "-f", existing])
                _run(["podman", "network", "rm", "-f", network])
                return None
            started.append(name)
            if part is spec["db"]:
                _await_database(part["publish"], timeout=timeout)
    except subprocess.TimeoutExpired:
        for existing in started:
            _run(["podman", "rm", "-f", existing])
        _run(["podman", "network", "rm", "-f", network])
        return None
    base_url = f"http://127.0.0.1:{spec['host_port']}"
    deployment = Deployment(
        subject=subject, base_url=base_url,
        dsn=f"postgresql://postgres:xtenant@127.0.0.1:"
            f"{spec['db']['publish'].split(':')[1]}/windmill",
        network=network, container_names=started)

    deadline = time.time() + timeout
    while time.time() < deadline:
        if is_reachable(base_url, spec["wait_path"]):
            return deployment
        time.sleep(3.0)
    teardown(deployment)
    return None


def _await_database(publish: str, timeout: float) -> None:
    host_port = publish.split(":")[1]
    deadline = time.time() + timeout
    while time.time() < deadline:
        probe = _run(["podman", "exec", "xtenant-wm-db",
                      "pg_isready", "-U", "postgres"], timeout=30.0)
        if probe.returncode == 0:
            return
        time.sleep(2.0)


def teardown(deployment: Deployment) -> None:
    """Remove every container and the network. Safe to call twice."""
    for name in deployment.container_names:
        _run(["podman", "rm", "-f", name])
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
            args.subject, "", "", spec["network"],
            [spec["db"]["name"], *[c["name"] for c in spec["containers"]]]))
        print(f"{args.subject}: torn down")
        return 0

    deployment = deploy(args.subject, timeout=args.timeout)
    if deployment is None:
        print(f"{args.subject}: could not be deployed on this host",
              file=sys.stderr)
        return 1
    print(f"{args.subject} at {deployment.base_url}\ndsn {deployment.dsn}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
