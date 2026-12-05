import json
import os
from pathlib import Path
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
