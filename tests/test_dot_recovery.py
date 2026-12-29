"""Fixture-only tests; no live application configuration or processes used."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    "dot_recovery", Path(__file__).resolve().parents[1] / "scripts" / "dot_recovery.py"
)
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.directory = self.root / ("a" * 64)
        self.directory.mkdir()
        self.file = self.directory / ".mcp.json"
        self.original = {
            "mcpServers": {
                "cua_repl": {"env_vars": ["PATH"], "command": "fixture",
                             "args": ["example"], "approval_mode": "unchanged"},
                "unrelated": {"fixture": True},
            },
            "unrelated": {"setting": "unchanged"},
        }
        self.write(self.original)

    def tearDown(self):
        self.temp.cleanup()

    def write(self, doc):
        self.file.write_text(json.dumps(doc), encoding="utf-8")

    def test_diagnose_is_read_only(self):
        raw = self.file.read_bytes()
        before = recovery.inspect(self.root)
        self.assertTrue(before["repair_needed"])
        self.assertEqual(self.file.read_bytes(), raw)
        self.assertEqual([x.name for x in self.directory.iterdir()], [".mcp.json"])

    def test_repair_backup_exact_and_preserves_everything_else(self):
        raw = self.file.read_bytes()
        before = recovery.inspect(self.root)
        result = recovery.apply(self.root, before["config_id"], before["sha256"])
        self.assertTrue(result["verified"])
        self.assertTrue(result["changed"])
        self.assertFalse(result["restart_performed"])
        self.assertEqual((self.directory / result["backup_filename"]).read_bytes(), raw)
        expected = copy.deepcopy(self.original)
        expected["mcpServers"]["cua_repl"]["env_vars"].append("USERPROFILE")
        expected["mcpServers"]["cua_repl"]["cwd"] = "workspace"
        self.assertEqual(json.loads(self.file.read_text()), expected)
        self.assertTrue((self.directory / "workspace").is_dir())
        after = recovery.inspect(self.root)
        self.assertFalse(after["repair_needed"])
        again = recovery.apply(self.root, after["config_id"], after["sha256"])
        self.assertFalse(again["changed"])
        self.assertEqual(len(list(self.directory.glob(".mcp.json.backup-*"))), 1)

    def test_stale_digest_refused(self):
        before = recovery.inspect(self.root)
        self.write(dict(self.original, unrelated={"changed": True}))
        raw = self.file.read_bytes()
        with self.assertRaises(recovery.RecoveryError):
            recovery.apply(self.root, before["config_id"], before["sha256"])
        self.assertEqual(self.file.read_bytes(), raw)
        self.assertFalse(list(self.directory.glob(".mcp.json.backup-*")))

    def test_wrong_id_refused(self):
        before = recovery.inspect(self.root)
        with self.assertRaises(recovery.RecoveryError):
            recovery.apply(self.root, "b" * 64, before["sha256"])

    def test_conflicting_cwd_refused(self):
        doc = copy.deepcopy(self.original)
        doc["mcpServers"]["cua_repl"]["cwd"] = "other"
        self.write(doc)
        with self.assertRaises(recovery.RecoveryError):
            recovery.inspect(self.root)

    def test_existing_workspace_file_refused(self):
        (self.directory / "workspace").write_text("do not modify")
        with self.assertRaises(recovery.RecoveryError):
            recovery.inspect(self.root)

    def test_invalid_env_refused(self):
        doc = copy.deepcopy(self.original)
        doc["mcpServers"]["cua_repl"]["env_vars"] = {"PATH": True}
        self.write(doc)
        with self.assertRaises(recovery.RecoveryError):
            recovery.inspect(self.root)


if __name__ == "__main__":
    unittest.main(verbosity=2)

