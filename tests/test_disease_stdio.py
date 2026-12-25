"""End-to-end stdio integration and latency test for mcp_servers.disease.server."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from PIL import Image

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from mcp_servers.disease.predict import DEFAULT_ONNX_MODEL

PROJECT_ROOT = Path(__file__).resolve().parents[1]


async def _invoke_detect_disease_stdio(image_path: str) -> tuple[dict, float]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(PROJECT_ROOT)
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_servers.disease.server"],
        cwd=str(PROJECT_ROOT),
        env=env,
    )

    start = time.perf_counter()
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("detect_disease", arguments={"image_path": image_path})
            elapsed = time.perf_counter() - start
            payload = json.loads(result.content[0].text)
            return payload, elapsed


class TestDiseaseStdioMCP(unittest.TestCase):
    @unittest.skipUnless(DEFAULT_ONNX_MODEL.is_file(), "ONNX model not present locally")
    def test_stdio_detect_disease_and_latency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            img_path = Path(tmp) / "leaf.png"
            Image.new("RGB", (224, 224), color=(34, 139, 34)).save(img_path)

            payload, elapsed = asyncio.run(_invoke_detect_disease_stdio(str(img_path)))
            print(f"\n[stdio detect_disease] latency={elapsed:.3f}s")

            self.assertTrue(payload["ok"])
            self.assertIsNone(payload["error"])
            data = payload["data"]
            self.assertFalse(data["is_mock"])
            self.assertIn("crop", data)
            self.assertIn("disease", data)
            self.assertIn("confidence", data)
            self.assertLess(elapsed, 20.0)


if __name__ == "__main__":
    unittest.main()
