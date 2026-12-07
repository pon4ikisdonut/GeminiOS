#!/usr/bin/env python3
"""Admin-only aggregate view. Uses Google Application Default Credentials, never client tokens."""
from collections import Counter
import json


def summarize(reports):
    totals = {"profiles": 0, "installations": 0}
    groups = {k: Counter() for k in ("country", "cpu", "ram", "gpu", "errors")}
    for report in reports:
        totals["profiles"] += int(report.get("profile") is True)
        totals["installations"] += int(report.get("installation") is True)
        for field in ("country", "cpu", "ram", "gpu"):
            if field in report:
                groups[field][report[field]] += 1
        groups["errors"].update(set(report.get("errors", [])))
    return {**totals, **{name: dict(counts.most_common()) for name, counts in groups.items()}}


if __name__ == "__main__":
    from google.cloud import firestore
    client = firestore.Client(project="geminios-2fe8d")
    docs = client.collection("aurora_reports").stream()
    print(json.dumps(summarize(doc.to_dict() for doc in docs), ensure_ascii=False, indent=2))
