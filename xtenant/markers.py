"""Per-tenant markers, and the guarantee that seeded data is synthetic.

The base paper decides whether a cross-principal request leaked by comparing
response similarity, which is why it needs a careful oracle to avoid false
positives. We do not have to: every record this instrument seeds carries a
marker that belongs to exactly one tenant, so a leak is the presence of a
string, not a judgement about similarity.

Markers are derived, not random, so a run is reproducible: the same tenant,
resource and index always give the same marker, and no state has to be carried
between the seeding step and the measuring step.

`is_synthetic` exists because the spec forbids real personal data absolutely.
It is a guard, not a formality: a seeding step that ever picked up a real
record should fail the suite rather than reach a subject system.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

#: `<tenant>-<resource>-<index>-<8 hex>`
MARKER_RE = r"[a-z0-9]+-[a-z0-9_]+-\d+-[0-9a-f]{8}"

#: Markers seeded per (tenant, resource). The replay module imports this
#: rather than keeping its own copy, so the seeder and the leak oracle cannot
#: disagree about how many markers exist.
DEFAULT_MARKERS_PER_RESOURCE = 2

_SEED = b"xtenant/markers/v1"
#: Shapes that indicate real-world personal data rather than a marker.
_PII_HINTS = (
    re.compile(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", re.I),   # email
    re.compile(r"\+?\d[\d\s().-]{7,}\d"),              # phone
)


@dataclass(frozen=True)
class SeededRecord:
    tenant: str
    resource: str
    index: int
    marker: str


def marker(tenant: str, resource: str, index: int) -> str:
    """A reproducible marker owned by exactly one tenant."""
    digest = hashlib.blake2s(
        f"{tenant}/{resource}/{index}".encode(), key=_SEED, digest_size=4
    ).hexdigest()
    return f"{tenant}-{resource}-{index}-{digest}"


def is_synthetic(record: SeededRecord) -> bool:
    """True if this record is a marker and carries nothing personal.

    The shape test comes first and is decisive for the marker: a string that
    fullmatches `MARKER_RE` is a derived identifier, not personal data. Running
    the personal-data heuristics over it as well produced false alarms, because
    an all-digit digest reads as a phone number. The heuristics therefore apply
    to the fields that carry free text.
    """
    if not re.fullmatch(MARKER_RE, record.marker):
        return False
    other = f"{record.tenant} {record.resource}"
    return not any(hint.search(other) for hint in _PII_HINTS)


def seeded_records(adapter, tenants: tuple[str, ...] = ("t1", "t2"),
                   per_resource: int = DEFAULT_MARKERS_PER_RESOURCE
                   ) -> list[SeededRecord]:
    """The synthetic records to seed for a subject, one marker each."""
    return [
        SeededRecord(tenant=tenant, resource=resource, index=index,
                     marker=marker(tenant, resource, index))
        for tenant in tenants
        for resource in adapter.resources()
        for index in range(1, per_resource + 1)
    ]
