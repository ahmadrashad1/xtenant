#!/usr/bin/env python3
"""The anonymisation rename, applied once, and its record.

The commercial subjects are published as "Subject A" (`crm_a`) and "Subject B"
(`crm_b`). This is the complete mapping. It is applied to file contents and
file names; the same mapping is applied to the registered predictions before
comparison, so the anonymisation cannot be mistaken for an edit to a prediction.
"""

#: (old, new), applied in order. Longer and more specific names first.
RENAMES = (
    ("CrmAAdapter", "CrmAAdapter"),
    ("Subject B", "Subject B"),
    ("crm_b", "crm_b"),
    ("Subject A", "Subject A"),
    ("crm_a", "crm_a"),
)
