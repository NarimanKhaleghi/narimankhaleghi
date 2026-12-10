#!/usr/bin/env python3
"""Static, offline QA for the profile repository (no network required).

Checks:
  - README exists, required sections present, no leftover markers, no secrets
  - every local file referenced by README exists (assets/ strict, generated/ soft)
  - every SVG under assets/ and generated/ parses as XML
  - every workflow YAML parses; every `uses:` is SHA-pinned; permissions + timeouts set
Exit code 1 on any failure; warnings never fail the run.
"""
import glob
import os
import re
import sys

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

KNOWN_GENERATED = {
    "contribution-snake.gif",
    "contribution-snake-dark.svg",
    "contribution-snake-light.svg",
    "contribution-3d-dark.svg",
    "contribution-3d-light.svg",
    "github-stats-dark.svg",
    "github-stats-light.svg",
    "top-languages-dark.svg",
    "top-languages-light.svg",
}

REQUIRED_SECTIONS = ["## About", "## Now", "## Featured work", "## Skills", "## GitHub in numbers", "## Connect"]
MARKER_RE = re.compile(r"(TODO|FIXME|XXX|【|】|\bundefined\b|\bNaN\b)")
SECRET_RE = re.compile(
    r"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|xox[bp]-|BEGIN (RSA|EC|OPENSSH|PRIVATE) KEY)"
)
ABS_PATH_RE = re.compile(r"(/home/|[A-Z]:\\)")
REF_RE = re.compile(r'(?:src|srcset)="([^"]+)"|\]\(([^)\s]+)\)')
SHA_RE = re.compile(r"^[0-9a-f]{40}$")

failures = []
warnings = []


def check_readme() -> None:
    path = os.path.join(ROOT, "README.md")
    if not os.path.exists(path):
        failures.append("README.md missing")
        return
    text = open(path, encoding="utf-8").read()
    for section in REQUIRED_SECTIONS:
        if section not in text:
            failures.append(f"README missing required section: {section}")
    for match in MARKER_RE.finditer(text):
        failures.append(f"README contains leftover marker: {match.group(0)!r}")
    for match in SECRET_RE.finditer(text):
        failures.append(f"README looks like it contains a secret: {match.group(0)[:12]}...")
    if ABS_PATH_RE.search(text):
        failures.append("README contains an absolute filesystem path")
    for m in REF_RE.finditer(text):
        ref = (m.group(1) or m.group(2) or "").strip()
        if not ref or ref.startswith(("http://", "https://", "mailto:", "data:", "#")):
            continue
        clean = ref.split("#")[0]
        if not clean:
            continue
        if clean.startswith("assets/"):
            if not os.path.exists(os.path.join(ROOT, clean)):
                failures.append(f"README references missing asset: {clean}")
        elif clean.startswith("generated/"):
            if not os.path.exists(os.path.join(ROOT, clean)):
                base = os.path.basename(clean)
                if base in KNOWN_GENERATED:
                    warnings.append(f"generated artifact not yet rendered (expected after first workflow run): {clean}")
                else:
                    failures.append(f"README references unknown generated file: {clean}")
        elif not os.path.exists(os.path.join(ROOT, clean)):
            failures.append(f"README references missing local file: {clean}")


def check_svgs() -> None:
    import xml.etree.ElementTree as ET

    paths = glob.glob(os.path.join(ROOT, "assets", "**", "*.svg"), recursive=True)
    paths += glob.glob(os.path.join(ROOT, "generated", "*.svg"))
    for path in sorted(paths):
        rel = os.path.relpath(path, ROOT)
        try:
            ET.parse(path)
        except ET.ParseError as err:
            failures.append(f"SVG failed to parse: {rel}: {err}")


def check_workflows() -> None:
    for path in sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml"))):
        rel = os.path.relpath(path, ROOT)
        text = open(path, encoding="utf-8").read()
        try:
            doc = yaml.safe_load(text)
        except yaml.YAMLError as err:
            failures.append(f"Workflow YAML failed to parse: {rel}: {err}")
            continue
        if not doc.get("permissions"):
            failures.append(f"Workflow missing explicit permissions block: {rel}")
        for job_name, job in (doc.get("jobs") or {}).items():
            if not isinstance(job, dict) or "timeout-minutes" not in job:
                failures.append(f"Workflow job missing timeout-minutes: {rel}:{job_name}")
        for owner_ref, ref in re.findall(r"uses:\s*([^\s]+)@([^\s]+)", text):
            if not SHA_RE.match(ref):
                failures.append(f"Workflow action not SHA-pinned: {rel}: {owner_ref}@{ref}")


def main() -> None:
    check_readme()
    check_svgs()
    check_workflows()
    for warn in warnings:
        print(f"WARN  {warn}")
    for fail in failures:
        print(f"FAIL  {fail}")
    print(f"validation: {len(failures)} failure(s), {len(warnings)} warning(s)")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
