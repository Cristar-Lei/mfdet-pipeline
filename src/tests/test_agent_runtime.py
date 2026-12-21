from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.tools.agent.runtime import AgentRuntime
from src.tools.agent.store import AgentStore


class AgentRuntimeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_root = Path(self.temp_dir.name)
        data_dir = self.project_root / "src" / "model" / "min_model" / "data"
        (data_dir / "checkpoints").mkdir(parents=True)
        (data_dir / "manifest").mkdir(parents=True)
        (data_dir / "origin").mkdir(parents=True)
        (self.project_root / "src" / "frontend" / "dist").mkdir(parents=True)
        (self.project_root / "src" / "frontend" / "dist" / "index.html").write_text("ok", encoding="utf-8")
        (data_dir / "checkpoints" / "resnet50_best.pth").write_bytes(b"model")
        (data_dir / "origin" / "crazing_1.jpg").write_bytes(b"image")
        self.runtime = AgentRuntime(self.project_root)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_status_and_models_list(self) -> None:
        status = self.runtime.invoke("status")
        self.assertTrue(status["success"])
        self.assertTrue(status["data"]["frontend_built"])
        models = self.runtime.invoke("models_list")
        self.assertTrue(models["success"])
        self.assertEqual(models["data"]["active_checkpoint"]["name"], "resnet50_best.pth")

    def test_job_store_persists_jobs_across_instances(self) -> None:
        store = AgentStore(self.project_root)
        job = store.create_job("mfdet.training_start", {"epochs": 1}, owner="tester")
        reloaded = AgentStore(self.project_root).get_job(job.id)
        self.assertIsNotNone(reloaded)
        assert reloaded is not None
        self.assertEqual(reloaded.tool, "mfdet.training_start")
        self.assertEqual(reloaded.owner, "tester")

    def test_training_rejects_out_of_range_epochs(self) -> None:
        result = self.runtime.invoke("mfdet.training_start", {"epochs": 999})
        self.assertFalse(result["success"])
        self.assertIn("outside", result["error"])

    def test_tool_rejects_identity_and_shell_arguments(self) -> None:
        result = self.runtime.invoke(
            "mfdet.training_start",
            {"epochs": 1, "command": "rm -rf /", "actor_open_id": "spoofed"},
        )
        self.assertFalse(result["success"])
        self.assertIn("Unexpected arguments", result["error"])

    def test_activation_requires_confirmation_before_side_effects(self) -> None:
        result = self.runtime.invoke(
            "mfdet.model_activate",
            {"checkpoint": "src/model/min_model/data/checkpoints/resnet50_best.pth", "confirm": False},
        )
        self.assertFalse(result["success"])
        self.assertIn("confirm=true", result["error"])

    def test_pipeline_rejects_path_outside_allowed_roots(self) -> None:
        result = self.runtime.invoke(
            "mfdet.pipeline_run",
            {"image_path": "../outside.jpg"},
        )
        self.assertFalse(result["success"])
        self.assertIn("outside", result["error"])

    def test_pipeline_batch_rejects_identity_fields(self) -> None:
        result = self.runtime.invoke(
            "mfdet.pipeline_batch",
            {"archive_path": "sample.zip", "actor_open_id": "spoofed"},
        )
        self.assertFalse(result["success"])
        self.assertIn("Unexpected arguments", result["error"])

    def test_batch_document_uses_shared_gateway_path(self) -> None:
        attachment_root = self.project_root / "shared-attachments"
        with patch.dict(
            os.environ,
            {
                "MFDET_CODEX_ATTACHMENT_ROOT": str(attachment_root),
                "MFDET_CODEX_ATTACHMENT_PREFIX": "/space/attachments",
            },
            clear=False,
        ):
            gateway_path, title = self.runtime._write_batch_document(
                "batch.zip",
                "# report\n\ncontent",
            )
        self.assertTrue(gateway_path.startswith("/space/attachments/reports/"))
        self.assertIn("batch.zip", title)
        local_path = attachment_root / "reports" / Path(gateway_path).name
        self.assertTrue(local_path.is_file())
        self.assertIn("content", local_path.read_text(encoding="utf-8"))

    def test_training_start_spawns_worker_without_blocking(self) -> None:
        with patch("src.tools.agent.runtime.subprocess.Popen") as popen:
            popen.return_value.pid = 4321
            result = self.runtime.invoke("mfdet.training_start", {"epochs": 2, "batch_size": 4})
        self.assertTrue(result["success"])
        self.assertEqual(result["data"]["status"], "queued")
        popen.assert_called_once()
        job = self.runtime.store.get_job(result["data"]["job_id"])
        self.assertIsNotNone(job)
        assert job is not None
        self.assertEqual(job.pid, 4321)


if __name__ == "__main__":
    unittest.main()
