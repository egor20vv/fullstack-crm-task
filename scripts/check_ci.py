"""Validate the YAML and failure gate of this repository's GitLab pipeline."""

import os
import shutil
import subprocess
from pathlib import Path

import yaml


class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate mapping keys instead of silently overriding jobs."""


def construct_mapping(loader, node, deep=False):
    loader.flatten_mapping(node)
    mapping = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise ValueError(f"Duplicate YAML key: {key}")
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, construct_mapping)


def validate() -> None:
    config = Path(__file__).resolve().parents[1] / ".gitlab-ci.yml"
    pipeline = yaml.load(config.read_text(encoding="utf-8"), Loader=UniqueLoader)
    stages = pipeline["stages"]
    assert stages == ["check", "build"], f"Unexpected stages: {stages}"
    checks = {"backend-check", "frontend-check"}
    jobs = {key: value for key, value in pipeline.items() if isinstance(value, dict) and "script" in value}
    assert jobs.keys() == checks | {"build-images"}, "Missing or unexpected jobs"

    for name, job in jobs.items():
        assert job["stage"] in stages, f"Unknown stage in {name}"
        assert isinstance(job["script"], list) and all(isinstance(command, str) for command in job["script"]), f"Invalid script in {name}"
        assert not job.get("allow_failure", False), f"Failure must block pipeline in {name}"
        assert job.get("when", "on_success") == "on_success", f"Unexpected failure policy in {name}"
        assert not job.get("rules") and not job.get("only") and not job.get("except"), f"Unexpected conditional job: {name}"
        for need in job.get("needs", []):
            assert need in jobs and stages.index(jobs[need]["stage"]) < stages.index(job["stage"]), f"Invalid dependency: {name} → {need}"
        if name in checks:
            assert job["stage"] == "check", f"{name} must run before build"

    assert jobs["build-images"]["stage"] == "build"
    assert set(jobs["build-images"]["needs"]) == checks, "Both check jobs must succeed before image builds"
    print("YAML valid. Both check jobs precede build-images and failures block the build.")

    shell = shutil.which("sh")
    if shell is None and os.name == "nt":
        git_shell = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "sh.exe"
        if git_shell.is_file():
            shell = str(git_shell)
    if shell:
        for name, job in jobs.items():
            subprocess.run([shell, "-n"], input="\n".join(job["script"]), text=True, check=True)
            print(f"Shell syntax valid: {name}")
    else:
        print("Shell syntax check skipped: sh is not available on PATH.")


if __name__ == "__main__":
    validate()
