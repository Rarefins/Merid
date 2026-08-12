#!/usr/bin/env python3
"""Download Blender 3.0.1's official OCIO data into the remote project."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import time
import urllib.request


ROOT_API = (
    "https://api.github.com/repos/blender/blender/contents/"
    "release/datafiles/colormanagement?ref=v3.0.1"
)
OUTPUT = Path("/root/autodl-tmp/thermal_sim/assets/blender_ocio_3_0_1")


def request_bytes(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "thermal-simulation-research/1.0"},
    )
    with urllib.request.urlopen(request, timeout=35) as response:
        return response.read()


def collect_files(api_url, destination, jobs):
    entries = json.loads(request_bytes(api_url).decode("utf-8"))
    destination.mkdir(parents=True, exist_ok=True)
    for entry in entries:
        target = destination / entry["name"]
        if entry["type"] == "dir":
            collect_files(entry["url"], target, jobs)
        elif entry["type"] == "file":
            jobs.append((entry["download_url"], target))


def download_file(job):
    url, target = job
    if target.exists() and target.stat().st_size > 0:
        return "cached", target, target.stat().st_size
    last_error = None
    for attempt in range(3):
        try:
            payload = request_bytes(url)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
            return "downloaded", target, len(payload)
        except OSError as exc:
            last_error = exc
            time.sleep(1.5 * (attempt + 1))
    return "failed", target, str(last_error)


def main():
    jobs = []
    collect_files(ROOT_API, OUTPUT, jobs)
    failures = []
    with ThreadPoolExecutor(max_workers=12) as executor:
        futures = [executor.submit(download_file, job) for job in jobs]
        for future in as_completed(futures):
            status, target, detail = future.result()
            print("{:10s} {:8s} {}".format(status, str(detail), target), flush=True)
            if status == "failed":
                failures.append(target)
    config = OUTPUT / "config.ocio"
    if not config.exists() or config.stat().st_size < 8000:
        raise RuntimeError("Blender OCIO config download is incomplete")
    if failures:
        raise RuntimeError("Failed to download {} OCIO files".format(len(failures)))
    files = [path for path in OUTPUT.rglob("*") if path.is_file()]
    print("Downloaded {} official Blender OCIO files".format(len(files)))


if __name__ == "__main__":
    main()
