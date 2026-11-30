"""Run the real test suite and bind its JUnit result to the tested source."""
import json
import platform
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agentx.evidence import digest, require_sources, source_hashes


def main():
    sources = source_hashes(ROOT, "tests")
    result_path = ROOT / "outputs/test_results.xml"
    proof = ROOT / "outputs/test_provenance.json"
    # A failed/interrupted new run must never retain a successful provenance file.
    proof.unlink(missing_ok=True)
    (ROOT / '.cache' / 'test-runs').mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
               "--basetemp", str(ROOT / '.cache' / 'test-runs' / uuid.uuid4().hex), "--junitxml", str(result_path)]
    result = subprocess.run(command, cwd=ROOT)
    if result.returncode:
        raise SystemExit(result.returncode)
    require_sources(ROOT, "tests", sources)
    suites = ET.parse(result_path).getroot().findall("testsuite")
    count = sum(int(s.attrib["tests"]) for s in suites)
    if count < 65 or any(int(s.attrib.get(k, 0)) for s in suites
                         for k in ("failures", "errors", "skipped")):
        raise ValueError("Incomplete passing test run")
    proof.write_text(json.dumps(dict(status="passed", tests=count,
        python=platform.python_version(), command=command[1:],
        source_sha256=sources, junit_sha256=digest(result_path)), indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
