"""Hardware selection and deployment checks without changing the user runtime."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import hardware
import whisper_runtime as runtime
from build_whisper import DEFAULTS, configuration, verify_backend


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.hw = dict(arch="120", backend="CUDA", targets=["89", "120"],
                       cuda_missing=[], vk_missing=[], tools=[])

    def test_select_detected_cuda(self):
        with patch.object(hardware, "probe", return_value="NVIDIA GeForce RTX 5080, 12.0, 620.85"):
            self.assertEqual(hardware.nvidia_cards()[0][1], "120")
        backend, flags = configuration(DEFAULTS, self.hw)
        self.assertEqual(backend, "CUDA")
        self.assertIn("-DCMAKE_CUDA_ARCHITECTURES=120", flags)
        self.assertIn("-DGGML_VULKAN=OFF", flags)

    def test_reject_stale_target_or_toolkit(self):
        with self.assertRaisesRegex(ValueError, "sm_120"):
            configuration(dict(DEFAULTS, arch="89"), self.hw)
        with self.assertRaisesRegex(ValueError, "compiler"):
            configuration(DEFAULTS, dict(self.hw, targets=["89"]))

    def test_cpu_and_vulkan_without_cuda(self):
        for backend in ("Vulkan", "CPU"):
            name, flags = configuration(dict(DEFAULTS, backend=backend),
                                        dict(self.hw, cuda_missing=["nvcc"]))
            self.assertEqual(name, backend)
            self.assertIn("-DGGML_CUDA=OFF", flags)
            self.assertFalse(any("CUDA_ARCHITECTURES" in flag for flag in flags))

    def test_gpu_build_cannot_pass_with_cpu_inference(self):
        verify_backend("CUDA", "whisper_backend_init_gpu: using CUDA0 backend")
        verify_backend("Vulkan", "whisper_backend_init_gpu: using Vulkan0 backend")
        with self.assertRaises(RuntimeError):
            verify_backend("CUDA", "whisper_backend_init_gpu: no GPU found")

    def test_switch_and_restore(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(runtime, "DATA", root), patch.object(runtime, "OLD_DATA", root/"old"), \
                    patch.object(runtime, "STATE", root/"selection.json"):
                for name in ("build-cpu", "build-cuda"):
                    (root/name).mkdir()
                    runtime.write_json(root/name/"build.json", {})
                    runtime.select_runtime(name)
                with self.assertRaises(ValueError):
                    runtime.select_runtime("build-missing")
                self.assertEqual(runtime.selection()["active"], "build-cuda")
                runtime.select_runtime(runtime.selection()["previous"])
                self.assertEqual(runtime.selection()["active"], "build-cpu")
                runtime.select_runtime("")
                self.assertEqual(runtime.choose_runtime(), runtime.ROOT)
