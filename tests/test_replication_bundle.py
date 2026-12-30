"""Check the portable archive from a directory outside the source tree."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

from workshop.countervotes.build_replication import inputs, write_archive


def test_standalone_payload_and_tamper_detection(tmp_path):
    paths = inputs()
    for module in ("engine", "simulation"):
        key = f"mafia_lab/{module}.py"
        assert paths[key].as_posix().endswith("results/v41/source/" + key)
    assert set(k.split("/")[3] for k in paths if k.endswith("/manifest.json")) == {
        "v51",
        "v52",
        "v53",
        "v54",
        "v55",
        "v56",
        "v57",
        "v59",
        "v60",
    }
    assert all(not p.is_absolute() for p in map(Path, paths))
    files = {name: path.read_bytes() for name, path in paths.items()}
    key = "scripts/verify_countervote_components_v51.py"
    assert files[key] != files["workshop/countervotes/results/v51/source/" + key]
    archive = tmp_path / "bundle.zip"
    write_archive(archive, "replication", files)
    with ZipFile(archive) as z:
        assert z.testzip() is None
        z.extractall(tmp_path)
    root = tmp_path / "replication"
    manifest = json.loads((root / "MANIFEST.json").read_text())["sha256"]
    assert manifest == {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    script = root / "reproduce.py"
    (root / key).write_text("changed\n")
    result = subprocess.run(
        [sys.executable, "-I", script, "--experiment", "v60"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0 and key in result.stderr
    assert not (root / "outputs").exists()
