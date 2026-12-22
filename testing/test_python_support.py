"""Keep the Python versions advertised on PyPI in sync with CI."""

from pathlib import Path

import tomllib
import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_python_classifiers_match_test_matrices():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    prefix = "Programming Language :: Python :: "
    advertised = {
        label.removeprefix(prefix)
        for label in project["project"]["classifiers"]
        if label.startswith(prefix + "3.")
    }
    workflow = ROOT / ".github/workflows/python-testing.yml"
    jobs = yaml.safe_load(workflow.read_bytes())["jobs"]
    tested = {
        version
        for job in ("tests", "legacy-runtime")
        for version in jobs[job]["strategy"]["matrix"]["python"]
    }
    assert advertised == tested
