"""CI-only clean wheel installation and console smoke test outside the checkout."""

import json
import os
import subprocess
import tempfile
import venv
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    (wheel,) = (root / "dist").glob("recallfence-*.whl")
    example = root / "examples" / "lexical"
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder).resolve()
        if work.is_relative_to(root):
            raise RuntimeError("Select a temporary directory outside the repository")
        env = os.environ.copy()
        for name in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV"):
            env.pop(name, None)
        env["PYTHONUTF8"] = "1"
        venv.create(work / "env", with_pip=True)
        bindir = work / "env" / ("Scripts" if os.name == "nt" else "bin")
        python = bindir / ("python.exe" if os.name == "nt" else "python")
        cli = bindir / ("recallfence.exe" if os.name == "nt" else "recallfence")
        subprocess.run(
            [python, "-I", "-m", "pip", "--isolated", "install", wheel],
            cwd=work,
            env=env,
            check=True,
        )
        demo = subprocess.run([cli, "demo"], cwd=work, env=env, capture_output=True)
        if demo.returncode != 1 or b"max_critical_regressions" not in demo.stdout or demo.stderr:
            raise RuntimeError(f"Unexpected demo outcome: {demo}")
        candidate = work / "candidate.jsonl"
        with candidate.open("wb") as output:
            subprocess.run(
                [python, "-I", example / "retrieve.py"],
                stdout=output,
                cwd=work,
                env=env,
                check=True,
            )
        result = subprocess.run(
            [
                cli,
                "compare",
                "--golden",
                example / "golden.jsonl",
                "--baseline",
                example / "baseline.jsonl",
                "--candidate",
                candidate,
                "--policy",
                example / "policy.yaml",
                "--format",
                "json",
            ],
            cwd=work,
            env=env,
            capture_output=True,
            check=True,
        )
        if result.stderr or json.loads(result.stdout)["status"] != "PASS":
            raise RuntimeError(f"Unexpected comparison outcome: {result}")
        print(f"{wheel.name} passed isolated demo (1) and comparison (0)")


if __name__ == "__main__":
    main()
