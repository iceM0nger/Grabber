"""Read-only hardware and toolkit probes. Run on a worker thread."""
from pathlib import Path
import csv
import os
import re
import shutil
import subprocess


def probe(*args):
    try:
        proc = subprocess.run(args, capture_output=True, timeout=6, text=True, errors="replace")
        return proc.stdout.strip() if not proc.returncode else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def nvidia_cards():
    data = probe("nvidia-smi", "--query-gpu=name,compute_cap,driver_version",
                 "--format=csv,noheader,nounits")
    cards = []
    for row in csv.reader(data.splitlines(), skipinitialspace=True):
        if len(row) == 3 and re.fullmatch(r"\d+\.\d+", row[1]):
            cards.append((row[0], row[1].replace(".", ""), row[2]))
    if not cards:
        for path in Path("/proc/driver/nvidia/gpus").glob("*/information"):
            try:
                match = re.search(r"^Model:\s*(.+)", path.read_text(), re.M)
                if match:
                    name = match[1].strip()
                    cards.append((name, "120" if "GeForce RTX 50" in name else "", ""))
            except OSError:
                continue
    return cards


def default_toolkit():
    nvcc = shutil.which("nvcc")
    return os.environ.get("CUDA_HOME") or os.environ.get("CUDA_PATH") or (
        str(Path(nvcc).resolve().parent.parent) if nvcc else "/opt/cuda")


def inspect_hardware(toolkit):
    cards = nvidia_cards()
    names = [f"{name}  ·  sm_{arch or '?'}" + (f"  ·  driver {drv}" if drv else "")
             for name, arch, drv in cards]
    vulkan = probe("vulkaninfo", "--summary")
    devices = [line.split("=", 1)[1].strip() for line in vulkan.splitlines()
               if "deviceName" in line and "=" in line and "llvmpipe" not in line.lower()]
    if not devices:
        for card in Path("/sys/class/drm").glob("card[0-9]*"):
            try:
                vendor = (card / "device/vendor").read_text().strip()
                chip = (card / "device/device").read_text().strip()
            except OSError:
                continue
            if vendor == "0x10de" and cards:
                continue
            label = {"0x1002": "AMD", "0x8086": "Intel", "0x10de": "NVIDIA"}.get(vendor, vendor)
            names.append(f"{label}  ·  PCI {chip}")
    root = Path(toolkit).expanduser().resolve()
    nvcc = root / "bin/nvcc"
    release = re.search(r"release ([\d.]+)", probe(str(nvcc), "--version"))
    targets = re.findall(r"sm_(\d+)", probe(str(nvcc), "--list-gpu-code"))
    arch = cards[0][1] if cards else ""
    issues = []
    if not release:
        issues.append("nvcc")
    for lib in ("libcudart", "libcublas"):
        if not any((root / d / (lib + ".so")).exists() for d in ("lib64", "lib", "targets/x86_64-linux/lib")):
            issues.append(lib)
    vk_missing = []
    if not shutil.which("glslc"):
        vk_missing.append("glslc")
    if not Path("/usr/include/vulkan/vulkan.h").exists():
        vk_missing.append("Vulkan headers")
    if not (Path("/usr/lib/libvulkan.so").exists() or Path("/usr/lib/x86_64-linux-gnu/libvulkan.so").exists()):
        vk_missing.append("Vulkan loader")
    cuda_ok = arch and arch in targets and not issues
    choice = "CUDA" if cuda_ok else "Vulkan" if devices and not vk_missing else "CPU"
    tools = [n for n in ("cmake", "ninja", "cc", "c++") if not shutil.which(n)]
    cuda_summary = release[1] if release else "Unavailable"
    if issues:
        cuda_summary += " · missing " + ", ".join(issues)
    if arch and targets and arch not in targets:
        cuda_summary += f" · compiler lacks sm_{arch}"
    vk_summary = ", ".join(devices) or "No device confirmed by vulkaninfo"
    if vk_missing:
        vk_summary += " · missing " + ", ".join(vk_missing)
    report = "\n".join(names or ["No GPU identified"])
    report += f"\nCUDA   {cuda_summary}\nVulkan   {vk_summary}\n"
    report += "Missing tools   " + ", ".join(tools) if tools else "CMake, Ninja and C/C++ compilers found"
    return dict(report=report, backend=choice, arch=arch, targets=targets,
                tools=tools, cuda_missing=issues, vk_missing=vk_missing)
