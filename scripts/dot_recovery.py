#!/usr/bin/env python3
"""Manually invoked recovery helper: read-only by default; no process control."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from datetime import datetime, timezone

ID_PATTERN = re.compile(r"[0-9a-f]{64}")
CONFIG_FILENAME = ".mcp.json"
MAX_CONFIG_BYTES = 2 * 1024 * 1024


class RecoveryError(Exception):
    pass


def fail(message):
    raise RecoveryError(message)


def reparse(path: Path) -> bool:
    info = path.lstat()
    return path.is_symlink() or bool(
        getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    )


def plain_dir(path: Path) -> None:
    if reparse(path) or not path.is_dir():
        fail("Expected an ordinary directory: " + path.name)


def plain_file(path: Path) -> None:
    if reparse(path) or not path.is_file():
        fail("Expected an ordinary configuration file")


def generated_root() -> Path:
    if os.name != "nt":
        fail("This helper supports Windows only")
    appdata = os.environ.get("APPDATA")
    if not appdata:
        fail("APPDATA is missing")
    base = Path(appdata)
    root = base / "Codex" / "web" / "Codex" / "executor-plugins" / "unified-computer-use"
    if not root.is_dir():
        fail("Generated Computer Use configuration directory not found")
    # Refuse redirects at each component under APPDATA.
    current = base
    for part in root.relative_to(base).parts:
        current = current / part
        plain_dir(current)
    return root


def newest(root: Path) -> Path:
    plain_dir(root)
    candidates = []
    for path in root.iterdir():
        if not ID_PATTERN.fullmatch(path.name):
            continue
        if reparse(path):
            fail("Unexpected reparse point in generated-config candidates")
        if not path.is_dir():
            continue
        # A newly generated incomplete directory is not safely ignorable.
        if not (path / CONFIG_FILENAME).is_file():
            fail("Generated candidate has no readable configuration; retry after app initialization")
        plain_file(path / CONFIG_FILENAME)
        candidates.append((path.stat().st_ctime_ns, path))
    if not candidates:
        fail("No generated configuration candidates")
    candidates.sort(key=lambda t: t[0], reverse=True)
    if len(candidates) > 1 and candidates[0][0] == candidates[1][0]:
        fail("Newest candidate is ambiguous; no repair attempted")
    return candidates[0][1]


def read_config(path: Path):
    plain_file(path)
    if path.stat().st_size > MAX_CONFIG_BYTES:
        fail("Configuration is larger than expected")
    raw = path.read_bytes()
    if len(raw) > MAX_CONFIG_BYTES:
        fail("Configuration is larger than expected")
    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                fail("Duplicate JSON key; refusing unsupported configuration")
            result[key] = value
        return result
    doc = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    if not isinstance(doc, dict):
        fail("Expected a JSON object")
    servers = doc.get("mcpServers")
    if not isinstance(servers, dict) or not isinstance(servers.get("cua_repl"), dict):
        fail("cua_repl is missing; not the known defect")
    server = servers["cua_repl"]
    env_vars = server.get("env_vars")
    if not isinstance(env_vars, list) or not all(isinstance(item, str) for item in env_vars):
        fail("Unsupported env_vars structure")
    if len(env_vars) != len(set(env_vars)):
        fail("Duplicate env_vars; refusing ambiguous configuration")
    if any(item != "USERPROFILE" and item.casefold() == "userprofile" for item in env_vars):
        fail("Noncanonical USERPROFILE entry; refusing ambiguous configuration")
    if "cwd" in server and server["cwd"] != "workspace":
        fail("Existing cwd differs from workspace; refusing to overwrite it")
    return raw, doc, server


def directory_state(directory: Path) -> bool:
    workspace = directory / "workspace"
    if workspace.exists() or workspace.is_symlink():
        plain_dir(workspace)
        return True
    return False


def inspect(root: Path):
    candidate = newest(root)
    raw, _, server = read_config(candidate / CONFIG_FILENAME)
    state = {
        "config_id": candidate.name,
        "candidate_selection": "unique newest by creation time; not proof of active executor",
        "sha256": hashlib.sha256(raw).hexdigest(),
        "has_userprofile": "USERPROFILE" in server["env_vars"],
        "has_workspace_cwd": server.get("cwd") == "workspace",
        "workspace_exists": directory_state(candidate),
    }
    state["repair_needed"] = not all(
        state[key] for key in ("has_userprofile", "has_workspace_cwd", "workspace_exists")
    )
    return state


def apply(root: Path, config_id: str, expected_digest: str):
    if not ID_PATTERN.fullmatch(config_id) or not ID_PATTERN.fullmatch(expected_digest):
        fail("Expected explicit configuration ID and SHA-256 from diagnosis")
    before = inspect(root)
    if before["config_id"] != config_id or before["sha256"] != expected_digest:
        fail("Candidate or bytes changed since diagnosis; repeat diagnosis and authorization")
    if not before["repair_needed"]:
        return {"changed": False, "reason": "already healthy", "config_id": config_id}
    directory = root / config_id
    target = directory / CONFIG_FILENAME
    plain_dir(directory)
    raw, doc, server = read_config(target)
    if hashlib.sha256(raw).hexdigest() != expected_digest:
        fail("Configuration changed; repeat diagnosis")
    if not os.environ.get("USERPROFILE") and os.name == "nt":
        fail("USERPROFILE not set in current environment; no repair attempted")
    changes = []
    if "USERPROFILE" not in server["env_vars"]:
        server["env_vars"] = [*server["env_vars"], "USERPROFILE"]
        changes.append("added USERPROFILE to env_vars")
    if "cwd" not in server:
        server["cwd"] = "workspace"
        changes.append("set cwd to workspace")
    create_workspace = not directory_state(directory)
    if create_workspace:
        changes.append("created workspace directory")
    replacement = (json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup = directory / (CONFIG_FILENAME + ".backup-" + now)
    # Backup first; never overwrite any existing backup.
    with backup.open("xb") as file:
        file.write(raw)
        file.flush()
        os.fsync(file.fileno())
    if backup.read_bytes() != raw:
        fail("Backup verification failed")
    if newest(root) != directory or target.read_bytes() != raw:
        fail("Configuration changed after backup; no replacement")
    if create_workspace:
        (directory / "workspace").mkdir(exist_ok=False)
        plain_dir(directory / "workspace")
    if not changes:
        fail("Unexpected empty repair")
    # Same-directory temporary file, identity/hash recheck, then atomic replacement.
    if replacement != raw and (not before["has_userprofile"] or not before["has_workspace_cwd"]):
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(prefix=".mcp-recovery-", suffix=".tmp",
                                             dir=directory, delete=False) as file:
                tmp_path = Path(file.name)
                file.write(replacement)
                file.flush()
                os.fsync(file.fileno())
            plain_file(target)
            if newest(root) != directory or target.read_bytes() != raw:
                fail("Configuration changed before replacement; no replacement")
            os.replace(tmp_path, target)
            tmp_path = None
        finally:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
    after = inspect(root)
    if after["config_id"] != config_id or after["repair_needed"]:
        fail("Post-repair check failed; keep backup and investigate")
    # Verify that the only semantic differences are the two documented keys.
    _, verified_doc, _ = read_config(target)
    if verified_doc != doc:
        fail("Post-repair content verification failed")
    return {
        "changed": True,
        "config_id": config_id,
        "backup_filename": backup.name,
        "changes": changes,
        "verified": True,
        "restart_performed": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="explicit authorized repair")
    parser.add_argument("--config-id", help="exact ID from read-only diagnostic")
    parser.add_argument("--expected-sha256", help="exact digest from diagnostic")
    args = parser.parse_args()
    try:
        root = generated_root()
        if args.apply:
            if not (args.config_id and args.expected_sha256):
                fail("--apply requires --config-id and --expected-sha256")
            result = apply(root, args.config_id, args.expected_sha256)
        else:
            if args.config_id or args.expected_sha256:
                fail("ID and SHA-256 arguments require --apply")
            result = inspect(root)
        print(json.dumps(result, indent=2))
    except (RecoveryError, OSError, UnicodeError, ValueError, TypeError) as error:
        # Avoid dumping raw configuration or unrelated environment data.
        if isinstance(error, RecoveryError):
            message = str(error)
        else:
            message = type(error).__name__ + ": inspect the local failure in context"
        print(json.dumps({"error": message, "repair_success_confirmed": False}))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

