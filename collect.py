#!/usr/bin/python3
"""Publish host-only counters atomically for node_exporter's textfile collector."""
import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

lines = []


def run(*args):
    try:
        return subprocess.run(args, timeout=10, capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def metric(name, value, **labels):
    if value is None:
        return
    tags = ",".join(f"{k}={json.dumps(v)}" for k, v in labels.items())
    lines.append(f"lab_{name}{{{tags}}} {float(value)}\n")


for dev in Path("/sys/block").iterdir():
    if not dev.name.startswith(("sd", "nvme")):
        continue
    data = json.loads(run("smartctl", "-a", "-j", "/dev/" + dev.name) or "{}")
    passed = data.get("smart_status", {}).get("passed")
    metric("smart_available", passed is not None, device=dev.name)
    metric("smart_passed", passed, device=dev.name)
    metric("disk_temperature_celsius", data.get("temperature", {}).get("current"), device=dev.name)

for cert in Path("/etc/kubernetes/pki").rglob("*.crt"):
    end = run("openssl", "x509", "-in", str(cert), "-noout", "-enddate")
    if end.startswith("notAfter="):
        dt = datetime.datetime.strptime(end[9:], "%b %d %H:%M:%S %Y GMT")
        metric("pki_expiry_seconds", dt.replace(tzinfo=datetime.timezone.utc).timestamp(), cert=str(cert))

if shutil.which("zpool"):
    for line in run("zpool", "list", "-Hp", "-o", "name,health,size,free").splitlines():
        pool, health, size, free = line.split()
        metric("zpool_online", health == "ONLINE", pool=pool)
        metric("zpool_free_ratio", int(free) / int(size), pool=pool)

for line in run("nvidia-smi", "--query-gpu=index,utilization.gpu,temperature.gpu",
                "--format=csv,noheader,nounits").splitlines():
    values = line.split(", ")
    if len(values) == 3:
        for key, value in zip(("busy_percent", "temperature_celsius"), values[1:]):
            if value.isdigit():
                metric("gpu_" + key, value, gpu="nvidia" + values[0])

for card in Path("/sys/class/drm").glob("card[0-9]*"):
    if "-" in card.name or not (card / "device/vendor").exists():
        continue
    driver = (card / "device/driver").resolve().name
    gpu = driver + "-" + card.name
    busy = card / "device/gpu_busy_percent"
    if busy.exists():
        metric("gpu_busy_percent", busy.read_text(), gpu=gpu)
    if driver in ("i915", "xe"):
        for freq in (card / "gt/gt0/rps_act_freq_mhz", card / "gt_act_freq_mhz",
                     card / "device/tile0/gt0/freq0/act_freq"):
            if freq.exists():
                metric("gpu_clock_mhz", freq.read_text(), gpu=gpu)
                break
        sample = run("timeout", "-s", "INT", "3", "intel_gpu_top", "-J", "-s", "800",
                     "-d", "drm:/dev/dri/" + card.name)
        try:
            engines = json.loads(sample)[-1]["engines"]
        except (ValueError, KeyError, IndexError, TypeError):
            engines = {}
        metric("gpu_engine_sample", bool(engines), gpu=gpu)
        for engine, stats in engines.items():
            metric("gpu_busy_percent", stats.get("busy"), gpu=gpu, engine=engine)

metric("collection_timestamp_seconds", time.time())
dst = Path("/var/lib/lab-metrics/host.prom")
tmp = dst.with_suffix(".tmp")
tmp.write_text("".join(lines))
os.chmod(tmp, 0o644)
tmp.replace(dst)
