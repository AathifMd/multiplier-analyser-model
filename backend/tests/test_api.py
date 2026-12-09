from __future__ import annotations

import math
import unittest

from fastapi.testclient import TestClient

from backend.app.main import app


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_health_and_dataset_summary_report_real_readiness(self) -> None:
        health = self.client.get("/api/health")
        summary = self.client.get("/api/dataset/summary")

        self.assertEqual(health.status_code, 200)
        self.assertTrue(health.json()["prediction_model_ready"])
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json()["sample_count"], 53)
        self.assertTrue(summary.json()["validation"]["passed"])
        self.assertEqual(summary.json()["models"]["data_path_delay_ns"]["status"], "unavailable")
        self.assertEqual(summary.json()["models"]["total_power_w"]["status"], "unavailable")

    def test_upload_analysis_uses_backend_parser_and_preserves_missing_metrics(self) -> None:
        report = b"""| Design : array_multiplier |
| Device : xc7a50tcpg236-1 |
| Tool Version : Vivado v.2018.3 (64-bit) |
| Site Type | Used | Fixed | Available | Util% |
+------------+------+-------+-----------+-------+
| Slice LUTs | 12 | 0 | 100 | 12.00 |
"""
        response = self.client.post(
            "/api/reports/analyze",
            files={"file": ("array_multiplier_utilization_placed.rpt", report, "text/plain")},
        )

        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["resources"]["lut"]["value"], 12)
        self.assertIsNone(payload["timing"]["delay"])
        self.assertIsNone(payload["power"]["total"])
        self.assertFalse(payload["availability"]["hasTiming"])

    def test_upload_analysis_rejects_unrecognized_report_content(self) -> None:
        response = self.client.post(
            "/api/reports/analyze",
            files={"file": ("unknown.rpt", b"not a Vivado report", "text/plain")},
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn("Supported uploads", response.json()["detail"])

    def test_prediction_returns_trained_model_and_rejects_unobserved_input(self) -> None:
        status = self.client.get("/api/predictions/status")
        trained = status.json()["targets"]["lut_placed"]
        sample = trained["supported_inputs"][0]
        response = self.client.post(
            "/api/predictions",
            json={"target": "lut_placed", **sample},
        )

        self.assertEqual(response.status_code, 200, response.text)
        prediction = response.json()
        self.assertTrue(math.isfinite(prediction["prediction"]))
        self.assertGreater(prediction["eligible_samples"], 0)
        self.assertIn("mae", prediction["holdout_metrics"])
        self.assertEqual(prediction["unit"], "LUTs")
        self.assertEqual(
            prediction["target_definition"],
            "Slice LUTs Used in the Vivado fully placed utilization report",
        )
        self.assertEqual(prediction["inputs"], sample)

        unsupported = self.client.post(
            "/api/predictions",
            json={
                "target": "lut_placed",
                "architecture": "Array",
                "adder_type": "CIA",
                "bit_width": 32,
            },
        )
        self.assertEqual(unsupported.status_code, 422)


if __name__ == "__main__":
    unittest.main()
