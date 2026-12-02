"""Verify source provenance from Git trees without materializing CSV blobs."""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "reports" / "data_quality" / "source_manifest.json"


def csv_blobs_at(revision):
    output = subprocess.check_output(
        ["git", "-C", str(ROOT), "ls-tree", "-r", "-z", revision, "--", "data"],
        text=True,
    )
    result = {}
    for record in output.rstrip("\0").split("\0"):
        if record:
            metadata, path = record.split("\t", 1)
            _, object_type, object_id = metadata.split()
            if path.endswith(".csv"):
                assert object_type == "blob"
                result[path] = object_id
    return result


def test_source_manifest_matches_source_and_head_trees():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    files = manifest["files"]
    assert len(files) == 16
    assert all(entry["matches_source_git_blob"] for entry in files.values())
    expected = {path: entry["source_git_blob"] for path, entry in files.items()}
    assert csv_blobs_at(manifest["source_git_commit"]) == expected
    assert csv_blobs_at("HEAD") == expected
