#!/usr/bin/env python3

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from submitty_jobs import write_to_log


class TestWriteToJson(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.json_path = Path(self.tmp_dir.name) / "decoded.json"

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_creates_new_json_file(self):
        payload = {"filename": "a.pdf", "is_qr": True, "a_000.pdf": {"id": "alice"}}
        write_to_log.write_to_json(str(self.json_path), payload)

        with open(self.json_path, "r", encoding="utf-8") as json_file:
            self.assertEqual(json.load(json_file), payload)

    def test_merges_updates_into_existing_json_file(self):
        first = {"a_000.pdf": {"id": "alice", "page_count": 2}}
        second = {"b_000.pdf": {"id": "bob", "page_count": 3}}

        write_to_log.write_to_json(str(self.json_path), first)
        write_to_log.write_to_json(str(self.json_path), second)

        with open(self.json_path, "r", encoding="utf-8") as json_file:
            self.assertEqual(json.load(json_file), {**first, **second})

    def test_preserves_existing_file_when_dump_fails(self):
        initial = {"a_000.pdf": {"id": "alice", "page_count": 2}}
        write_to_log.write_to_json(str(self.json_path), initial)

        def failing_dump(data, fp, **kwargs):
            fp.write('{"partial":')
            fp.flush()
            raise RuntimeError("simulated interruption")

        with mock.patch("submitty_jobs.write_to_log.json.dump", side_effect=failing_dump):
            with self.assertRaises(RuntimeError):
                write_to_log.write_to_json(str(self.json_path), {"b_000.pdf": {"id": "bob"}})

        with open(self.json_path, "r", encoding="utf-8") as json_file:
            self.assertEqual(json.load(json_file), initial)

        leftover_tmps = list(Path(self.tmp_dir.name).glob("*.tmp"))
        self.assertEqual(leftover_tmps, [])

    def test_preserves_existing_file_when_replace_fails(self):
        initial = {"a_000.pdf": {"id": "alice", "page_count": 2}}
        write_to_log.write_to_json(str(self.json_path), initial)

        with mock.patch(
            "submitty_jobs.write_to_log.os.replace", side_effect=OSError("replace failed")
        ):
            with self.assertRaises(OSError):
                write_to_log.write_to_json(str(self.json_path), {"b_000.pdf": {"id": "bob"}})

        with open(self.json_path, "r", encoding="utf-8") as json_file:
            self.assertEqual(json.load(json_file), initial)

        leftover_tmps = list(Path(self.tmp_dir.name).glob("*.tmp"))
        self.assertEqual(leftover_tmps, [])

    def test_preserves_existing_file_permissions(self):
        initial = {"a_000.pdf": {"id": "alice"}}
        write_to_log.write_to_json(str(self.json_path), initial)
        os.chmod(self.json_path, 0o640)

        write_to_log.write_to_json(str(self.json_path), {"b_000.pdf": {"id": "bob"}})

        mode = os.stat(self.json_path).st_mode & 0o777
        self.assertEqual(mode, 0o640)

    def test_corrupted_existing_json_is_not_overwritten(self):
        corrupted = "{not valid json"
        self.json_path.write_text(corrupted, encoding="utf-8")

        with self.assertRaises(json.JSONDecodeError):
            write_to_log.write_to_json(str(self.json_path), {"b_000.pdf": {"id": "bob"}})

        self.assertEqual(self.json_path.read_text(encoding="utf-8"), corrupted)
        leftover_tmps = list(Path(self.tmp_dir.name).glob("*.tmp"))
        self.assertEqual(leftover_tmps, [])

    def test_uses_same_directory_temp_file_and_sidecar_lock(self):
        recorded_dirs = []
        real_mkstemp = tempfile.mkstemp

        def spy_mkstemp(*args, **kwargs):
            recorded_dirs.append(kwargs.get("dir"))
            return real_mkstemp(*args, **kwargs)

        with mock.patch("submitty_jobs.write_to_log.tempfile.mkstemp", side_effect=spy_mkstemp):
            write_to_log.write_to_json(str(self.json_path), {"a_000.pdf": {"id": "alice"}})

        self.assertEqual(recorded_dirs, [self.tmp_dir.name])
        self.assertTrue((Path(self.tmp_dir.name) / "decoded.json.lock").is_file())
