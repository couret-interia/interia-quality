from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from interia_quality.cosmos import cosmos_map, cosmos_timelapse
from interia_quality.multiverse import multiverse_3d, multiverse_gravity, multiverse_map
from interia_quality.reports import write_json_report


class GeneratedReportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        previous = Path.cwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(directory.name)

    def read_report(self, name):
        return json.loads(Path(name).read_text(encoding="utf-8"))

    def test_cosmos_timeline_uses_summary_from_its_map(self):
        self.assertEqual(cosmos_map.main(), 0)
        current = self.read_report("cosmos_map.json")
        previous_summary = self.read_report("cosmos_map_summary.json")
        write_json_report("cosmos_map_summary.json", {"python_issues": 999})

        self.assertEqual(cosmos_timelapse.record_snapshot(), 0)
        snapshot, = self.read_report("cosmos_timeline.json")
        self.assertEqual(snapshot["cosmos"], current)
        self.assertEqual(snapshot["summary"], previous_summary)

    def test_timeline_recovers_same_timestamp_snapshots_after_publication_failure(self):
        self.assertEqual(cosmos_map.main(), 0)
        instant = datetime(2026, 12, 5, 12, 0)

        def fail_index(path, data):
            if Path(path).name == "cosmos_timeline.json":
                raise OSError("timeline publication failed")
            return write_json_report(path, data)

        with patch.object(cosmos_timelapse, "datetime", wraps=datetime) as clock:
            clock.now.return_value = instant
            self.assertEqual(cosmos_timelapse.record_snapshot(), 0)
            previous = Path("cosmos_timeline.json").read_bytes()
            with patch.object(cosmos_timelapse, "write_json_report", side_effect=fail_index):
                with self.assertRaisesRegex(OSError, "timeline publication failed"):
                    cosmos_timelapse.record_snapshot()
            self.assertEqual(Path("cosmos_timeline.json").read_bytes(), previous)
            self.assertEqual(cosmos_timelapse.record_snapshot(), 0)

        snapshots = sorted(Path("cosmos_history").glob("*.json"))
        timeline = self.read_report("cosmos_timeline.json")
        self.assertEqual(len(snapshots), 3)
        self.assertEqual(
            timeline,
            sorted((self.read_report(path) for path in snapshots), key=lambda entry: entry["timestamp"]),
        )

    def test_timeline_preserves_snapshots_from_concurrent_commands(self):
        self.assertEqual(cosmos_map.main(), 0)
        root = str(Path(cosmos_timelapse.__file__).resolve().parents[2])
        environment = dict(os.environ, PYTHONPATH=root, PYTHONIOENCODING="utf-8")
        command = [sys.executable, "-m", "interia_quality.cli", "cosmos-timelapse"]
        processes = []
        try:
            for _ in range(3):
                processes.append(subprocess.Popen(command, env=environment,
                                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE))
            for process in processes:
                output, error = process.communicate(timeout=25)
                self.assertEqual(process.returncode, 0, (output, error))
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                    process.communicate()

        snapshots = sorted(Path("cosmos_history").glob("*.json"))
        timeline = self.read_report("cosmos_timeline.json")
        self.assertEqual(len(snapshots), 3)
        self.assertEqual(timeline, [self.read_report(path) for path in snapshots])

    def test_multiverse_3d_uses_one_map_even_if_other_exports_change(self):
        cosmos = {"cosmic_coherence_index": 0.6, "latex": {"files": {}}, "bibtex": {}}
        matrix = {"alpha": {"alpha": 0, "beta": 0.25},
                  "beta": {"alpha": 0.25, "beta": 0}}
        write_json_report("interia_multiverse_map.json", {
            "repos": {"alpha": "alpha", "beta": "beta"},
            "cosmos_maps": {"alpha": cosmos, "beta": cosmos},
            "distance_matrix": matrix,
            "star_score": {"alpha": 1.8, "beta": 1.8},
        })
        write_json_report("interia_multiverse_matrix.json", {})
        write_json_report("interia_multiverse_summary.json", {"star_score": {"alpha": 999}})
        self.assertEqual(multiverse_gravity.compute_gravity(), 0)
        expected = self.read_report("interia_multiverse_gravity.json")["edges"][0]["gravity"]
        write_json_report("interia_multiverse_gravity.json", {
            "edges": [{"a": "alpha", "b": "beta", "gravity": 999}],
        })

        self.assertEqual(multiverse_3d.main(), 0)
        alpha, beta = self.read_report("interia_multiverse_3d.json")["nodes"]
        self.assertEqual(alpha["score"], 1.8)
        self.assertEqual(beta["cci"], 0.6)
        self.assertEqual(alpha["links"], [{"target": "beta", "distance": 0.25, "gravity": expected}])

    def test_failed_derived_export_keeps_the_previous_primary_map(self):
        previous = {"star_score": {"previous": 1}}
        write_json_report("interia_multiverse_map.json", previous)

        def fail_summary(path, data):
            if path == "interia_multiverse_summary.json":
                raise OSError("simulated publication failure")
            return write_json_report(path, data)

        with patch.object(sys, "argv", ["multiverse-map", "missing"]), patch.object(
            multiverse_map, "write_json_report", side_effect=fail_summary,
        ):
            with self.assertRaisesRegex(OSError, "simulated publication failure"):
                multiverse_map.main()
        self.assertEqual(self.read_report("interia_multiverse_map.json"), previous)
