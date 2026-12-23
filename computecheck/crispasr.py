"""Build and observe the two pinned CrispASR CPU backends."""

import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request

PINS = {
    "before": ("CrispASR", "1d447874d9d67e5938875db848feaf44797a4101",
               "b695f1a6b7bce86eb1fbeee9f871aa66f852d7ef94bb046c692d3ca63c58edb4"),
    "after": ("CrispASR", "c4ade0fd565b02de066645358c04f9933e9b1fb7",
              "a8fe68b8942643ff90b0c74cd73509991a9fa61c2346a22dc750a9a7237d8ce8"),
    "ggml": ("ggml", "b2c04a757044b418009c9ec7b36485429f0b714e",
             "de25b1f87372f4dddde1611425c50f837f435a9dac84a2743569e096168e566f"),
}
# SHA-256 of sorted sha256sum lines for the regular files extracted from each pin.
TREE_SHA256 = {
    "before": "e864b2c79b1ab8f91b534fba12d8b4208561015b62ccab9466f326245a5ef33c",
    "after": "dec25cf08f1b2d98e6bda74d1b9b76ebd3a9e5625108c7f9da0a97d956d79370",
    "ggml": "adb73baec32eb3c6e1017b1cfdb60561d588f58c3f5e476d61807fed67e7c85e",
}
ROOT = Path(__file__).resolve().parents[1]


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def verify_tree(root: Path, key: str) -> None:
    """Reject drift in previously extracted sources, even with the original tarball."""
    checksum = hashlib.sha256()
    if root.is_symlink():
        raise ValueError(f"Unexpected link in source tree at {root}")
    for name in sorted(p.relative_to(root).as_posix() for p in root.rglob("*")):
        path = root / name
        if path.is_symlink():
            raise ValueError(f"Unexpected link in source tree at {path}")
        if path.is_file():
            checksum.update(f"{digest(path)}  {name}\n".encode("utf-8"))
    if checksum.hexdigest() != TREE_SHA256[key]:
        raise ValueError(f"Unexpected source tree at {root}. Use a fresh COMPUTECHECK_WORK directory.")


def source(work: Path, key: str) -> Path:
    """Cache downloads by upstream revision. Only extract checked regular files."""
    project, revision, expected = PINS[key]
    cache = work / "downloads"
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / (revision + ".tar.gz")
    if not archive.exists():
        url = f"https://codeload.github.com/CrispStrobe/{project}/tar.gz/{revision}"
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            part = Path(tmp) / "download"
            try:
                with urllib.request.urlopen(url, timeout=90) as response, part.open("wb") as f:
                    shutil.copyfileobj(response, f)
            except HTTPException as exc:
                raise RuntimeError(f"Interrupted download from {url}. {exc}") from exc
            if digest(part) != expected:
                raise ValueError(f"SHA-256 mismatch for {url}")
            part.replace(archive)
    elif digest(archive) != expected:
        raise ValueError(f"SHA-256 mismatch in {archive}. Remove the corrupt file and retry.")

    dest = work / revision
    if dest.is_dir():
        verify_tree(dest, key)
        return dest
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        root = Path(tmp) / "srcroot"
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar:
                if not member.isfile():
                    continue
                path = Path(member.name).relative_to(f"{project}-{revision}")
                if ".." in path.parts:
                    raise ValueError("Invalid archive path")
                if key != "ggml" and path.parts[0] not in ("src", "include"):
                    continue
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as src, target.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
        verify_tree(root, key)
        root.rename(dest)
    return dest


def build(work: Path, jobs: int) -> dict[str, Path]:
    if platform.system() != "Linux":
        raise RuntimeError("The native CPU probe requires Linux or WSL2.")
    if not shutil.which("cmake"):
        raise RuntimeError("CMake is required. Install cmake and a C++17 toolchain.")
    work = work.resolve()
    sources = {key: source(work, key) for key in PINS}
    output = work / "build"
    configure = ["cmake", "-S", str(ROOT), "-B", str(output), "-DCMAKE_BUILD_TYPE=Release",
                 f"-DGGML_DIR={sources['ggml']}", f"-Dbefore_DIR={sources['before']}",
                 f"-Dafter_DIR={sources['after']}"]
    if shutil.which("ninja") and not (output / "CMakeCache.txt").exists():
        configure += ["-G", "Ninja"]
    with (work / "build.log").open("w") as log:
        for cmd in (configure, ["cmake", "--build", str(output), "--parallel", str(jobs),
                                "--target", "probe-before", "probe-after"]):
            result = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=1200)
            if result.returncode:
                raise RuntimeError(f"Build failed (exit {result.returncode}). See {log.name}")
    return {name: output / "bin" / f"probe-{name}" for name in ("before", "after")}


def decode(line: str, mode: str, requested: int) -> dict:
    data = json.loads(line)
    if (not isinstance(data, dict) or data.get("mode") != mode or mode not in ("auto", "cpu")
            or type(data.get("requested")) is not int or data["requested"] != requested):
        raise ValueError("Probe did not confirm the requested configuration")
    handles = data.get("handles")
    if not isinstance(handles, list) or len(handles) != (2 if mode == "auto" else 1):
        raise ValueError("Unexpected number of CPU handles")
    for handle in handles:
        if (not isinstance(handle, dict) or type(handle.get("status")) is not int
                or handle["status"] != 0 or handle.get("arithmetic") is not True):
            raise ValueError("Graph execution or arithmetic failed")
        tasks = handle.get("tasks")
        if not isinstance(tasks, list) or not tasks:
            raise ValueError("Missing worker observations")
        indices, tids = set(), set()
        for task in tasks:
            if (not isinstance(task, list) or len(task) != 3
                    or not all(type(v) is int for v in task)):
                raise ValueError("Malformed worker observation")
            index, size, tid = task
            if size != len(tasks) or not 0 <= index < size or tid < 1:
                raise ValueError("Inconsistent worker observation")
            indices.add(index)
            tids.add(tid)
        if len(tids) != len(tasks) or len(indices) != len(tasks):
            raise ValueError("Duplicate worker or task index")
    # At both pins cohere_v2_free releases the primary backend last.
    return {"observed": len(handles[-1]["tasks"]), "handles": handles}


def measure(binary: Path, mode: str, requested: int) -> dict:
    with tempfile.TemporaryDirectory() as empty:
        proc = subprocess.run([str(binary.resolve()), mode, str(requested)], cwd=empty,
                              text=True, capture_output=True, timeout=30,
                              env={**os.environ, "LC_ALL": "C"})
    if proc.returncode:
        raise RuntimeError(f"Probe exited {proc.returncode}: {proc.stderr[-400:].strip()}")
    return decode(proc.stdout, mode, requested)
