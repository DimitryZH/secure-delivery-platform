#!/usr/bin/env python3
"""Verify/prepare only the retained release with its immutable reviewed toolchain.

This entry point neither signs nor deploys. Fresh cloud proof and separate action
authorization remain necessary; source compatibility is not rollback eligibility.
"""
import argparse
import hashlib
import importlib.util
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
spec = importlib.util.spec_from_file_location("current_release", HERE / "release.py")
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)

SNAPSHOT = "d0478f38680c869bf05a5401b3dd1bc602ececd2"
MANIFEST = HERE / "previous-release-v1.json"
MANIFEST_SHA = "146fc7ee9736836f56a70f399e4494c72f5e8f632e1e40cee4d953e545ab0678"
RELEASE = "sha256:f8b585b4334eddb2a7e4962ca54bfbdbc7fb96e7751083c57d3d3924f7459f25"
PRODUCER = "66b636f074ac9270a5b2617d27d3261ce0ec1872"
ACTIONS = {
    "verify": "cloudbuild/online-shop/complete.py",
    "inspect": "cloudbuild/online-shop/complete.py",
    "prepare": "deploy/online-shop/complete.py",
    "preflight": "deploy/online-shop/complete.py",
    "runtime": "deploy/online-shop/complete-acceptance.py",
    "signals": "deploy/online-shop/complete-acceptance.py",
    "capacity": "deploy/online-shop/complete-acceptance.py",
    "verify-release": "deploy/online-shop/complete-acceptance.py",
    "journey": "deploy/online-shop/complete-acceptance.py",
    "endpoint-journey": "deploy/online-shop/complete-acceptance.py",
}


def manifest():
    raw = MANIFEST.read_bytes().replace(b"\r\n", b"\n")
    r.require(r.sha(raw) == MANIFEST_SHA, "unreviewed_previous_release_manifest")
    value = r.decode(raw)
    r.require(value["snapshot_revision"] == SNAPSHOT and value["release_set_id"] == RELEASE
              and value["configuration_revision"] == PRODUCER, "previous_release_binding")
    return value


def candidate_bytes(raw):
    record = r.decode(raw)
    r.require(type(record) is dict and type(record.get("version")) is int and record["version"] == 2,
              "previous_release_candidate_required")
    identity = r.fingerprint({k: v for k, v in record.items() if k != "release_set_id"})
    r.require(record.get("release_set_id") == identity == RELEASE
              and record.get("configuration_revision") == PRODUCER, "unapproved_previous_release")
    return record


def materialize_snapshot(source, destination):
    """Closed file set, Git-object bytes/modes, hashes; never execute caller source."""
    value = manifest()
    r.require(source.revision == SNAPSHOT, "previous_snapshot_revision_mismatch")
    destination = Path(destination)
    r.require(not destination.exists(), "snapshot_destination_exists")
    for name, digest in value["files"].items():
        r.require(not Path(name).is_absolute() and ".." not in Path(name).parts,
                  "unsafe_previous_snapshot_path")
        mode = source.git("ls-tree", SNAPSHOT, "--", name).split()[0]
        r.require(mode in (b"100644", b"100755"), "unsafe_previous_snapshot_mode")
        raw = source.blob(name)
        r.require(hashlib.sha256(raw).hexdigest() == digest, "previous_snapshot_hash_mismatch")
        if name in ("deploy/environments.json", "deploy/release-binding.json", "deploy/online-shop/policy.json"):
            # Do not silently retarget an old verifier or discard recovery bindings.
            r.require((ROOT / name).read_bytes().replace(b"\r\n", b"\n") == raw,
                      "previous_snapshot_binding_changed")
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return destination


def command_line(action, snapshot, candidate, *, deployment=SNAPSHOT, **options):
    r.require(action in ACTIONS, "previous_release_action_not_allowed")
    r.require(re.fullmatch(r.SHA, deployment or ""), "invalid_deployment_revision")
    args = [sys.executable, "-I", "-B", str(snapshot / ACTIONS[action]), action,
            "--candidate", str(candidate)]
    if action in ("verify", "inspect"):
        args += ["--configuration-revision", PRODUCER]
    else:
        args += ["--deployment-revision", deployment]
        if action not in ("prepare", "preflight"):
            args += ["--configuration-revision", PRODUCER, "--validator-revision", SNAPSHOT]
    for name, value in options.items():
        if value is not None:
            args += ["--" + name.replace("_", "-"), value]
    return args


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=tuple(ACTIONS))
    parser.add_argument("--review-revision", required=True,
                        help="Current immutable canonical-main revision reviewing this dispatcher")
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--deployment-revision", default=SNAPSHOT)
    for name in ("output-dir", "snapshot", "since", "clouddeploy-release", "frontend"):
        parser.add_argument("--" + name)
    parser.add_argument("--armor-mode", choices=("preview", "enforcement"))
    args = parser.parse_args()
    try:
        raw = Path(args.candidate).read_bytes()
        candidate_bytes(raw)  # Reject unknown identities before Git or credentials.
        manifest()
        r.reviewed_configuration(args.review_revision)  # Includes this file and manifest.
        with r.fetched(r.SDP, SNAPSHOT) as source:
            source.git("fetch", "--no-tags", r.SDP + ".git", "main")
            source.git("merge-base", "--is-ancestor", SNAPSHOT, "FETCH_HEAD")
            with tempfile.TemporaryDirectory(prefix="sdp-previous-release-") as directory:
                snapshot = materialize_snapshot(source, Path(directory) / "reviewed")
                candidate = snapshot / "candidate.json"
                candidate.write_bytes(raw)
                options = {name: getattr(args, name) for name in
                           ("output_dir", "snapshot", "since", "clouddeploy_release", "armor_mode", "frontend")}
                for name in ("output_dir", "snapshot"):
                    if options[name] is not None:
                        options[name] = str(Path(options[name]).resolve())
                # Fixed reviewed programs and closed argparse options; no shell,
                # alternate contracts, source overrides, build or signing actions.
                command = command_line(args.action, snapshot, candidate,
                                       deployment=args.deployment_revision, **options)
                return subprocess.run(command, cwd=snapshot, check=False).returncode
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        print(json.dumps({"status": "failed", "reason": "previous_release_compatibility_blocked"}))
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
