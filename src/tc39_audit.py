from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional, Sequence
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "docs" / "tc39_manifest.json"
DEFAULT_SUBMODULE_DIR = ROOT / "vendor" / "tc39-proposals"
REMOTE_FILES = {
    "README.md": "https://raw.githubusercontent.com/tc39/proposals/main/README.md",
    "stage-0-proposals.md": "https://raw.githubusercontent.com/tc39/proposals/main/stage-0-proposals.md",
    "stage-1-proposals.md": "https://raw.githubusercontent.com/tc39/proposals/main/stage-1-proposals.md",
    "finished-proposals.md": "https://raw.githubusercontent.com/tc39/proposals/main/finished-proposals.md",
    "inactive-proposals.md": "https://raw.githubusercontent.com/tc39/proposals/main/inactive-proposals.md",
}
PROPOSAL_URL_RE = re.compile(r"https://github\.com/tc39/[A-Za-z0-9._-]+/?")
STAGE_HEADING_RE = re.compile(r"stage\s+([0-3])", re.IGNORECASE)
STAGE_SOURCE_RE = re.compile(r"stage-([0-3])-proposals\.md$", re.IGNORECASE)


@dataclass(frozen=True)
class ManifestEntry:
    feature: str
    proposal_url: str
    expected_status: str


@dataclass(frozen=True)
class UpstreamProposalEntry:
    proposal_url: str
    stage: str
    source_name: str
    heading: str


@dataclass(frozen=True)
class AuditResult:
    feature: str
    proposal_url: str
    expected_status: str
    observed_stage: str
    source_name: str

    @property
    def observed_status(self) -> str:
        return classify_stage(self.observed_stage)


class AuditError(RuntimeError):
    pass


class UpstreamLookupError(AuditError):
    pass


def normalize_url(url: str) -> str:
    return url.rstrip("/")


def classify_stage(stage: str) -> str:
    normalized = stage.strip().lower()
    if normalized == "finished":
        return "finished"
    if normalized.startswith("stage "):
        return "proposal"
    return normalized


def stage_from_source_name(source_name: str) -> str:
    normalized = source_name.lower()
    if normalized == "finished-proposals.md":
        return "finished"
    if normalized == "inactive-proposals.md":
        return "inactive"
    match = STAGE_SOURCE_RE.search(normalized)
    if match:
        return f"stage {match.group(1)}"
    return ""


def parse_manifest(path: Path) -> list[ManifestEntry]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise AuditError(f"Manifest must be a list: {path}")
    entries: list[ManifestEntry] = []
    for item in raw:
        if not isinstance(item, dict):
            raise AuditError(f"Manifest entry must be an object: {item!r}")
        feature = item.get("feature")
        proposal_url = item.get("proposal_url")
        expected_status = item.get("expected_status")
        if not all(isinstance(value, str) for value in (feature, proposal_url, expected_status)):
            raise AuditError(f"Manifest entry is missing required string fields: {item!r}")
        entries.append(
            ManifestEntry(
                feature=feature,
                proposal_url=normalize_url(proposal_url),
                expected_status=expected_status.strip().lower(),
            )
        )
    return entries


def extract_upstream_entries(markdown: str, source_name: str) -> list[UpstreamProposalEntry]:
    entries: list[UpstreamProposalEntry] = []
    current_heading = ""
    current_stage = ""
    default_stage = stage_from_source_name(source_name)

    for raw_line in markdown.splitlines():
        line = raw_line.strip()
        if line.startswith("#"):
            current_heading = line.lstrip("#").strip()
            current_stage = heading_to_stage(current_heading, source_name) or default_stage
            continue
        for url in PROPOSAL_URL_RE.findall(line):
            stage = current_stage or default_stage
            if not stage:
                continue
            entries.append(
                UpstreamProposalEntry(
                    proposal_url=normalize_url(url),
                    stage=stage,
                    source_name=source_name,
                    heading=current_heading or source_name,
                )
            )
    return entries


def heading_to_stage(heading: str, source_name: str) -> str:
    stage_from_source = stage_from_source_name(source_name)
    if stage_from_source:
        return stage_from_source
    if "finished" in heading.lower():
        return "finished"
    match = STAGE_HEADING_RE.search(heading)
    if match:
        return f"stage {match.group(1)}"
    return ""


def stage_rank(stage: str) -> int:
    normalized = stage.strip().lower()
    if normalized == "finished":
        return 5
    if normalized == "stage 3":
        return 4
    if normalized == "stage 2":
        return 3
    if normalized == "stage 1":
        return 2
    if normalized == "stage 0":
        return 1
    if normalized == "inactive":
        return 0
    return -1


def load_local_upstream_documents(proposals_dir: Path) -> dict[str, str]:
    documents: dict[str, str] = {}
    for name in REMOTE_FILES:
        path = proposals_dir / name
        if not path.exists():
            raise AuditError(f"Expected upstream file is missing: {path}")
        documents[name] = path.read_text(encoding="utf-8")
    return documents


def fetch_remote_upstream_documents(timeout: float = 15.0) -> dict[str, str]:
    documents: dict[str, str] = {}
    for name, url in REMOTE_FILES.items():
        try:
            with urlopen(url, timeout=timeout) as response:
                documents[name] = response.read().decode("utf-8")
        except URLError as exc:
            raise AuditError(
                "Unable to fetch TC39 upstream data. "
                "Try again with network access or provide --proposals-dir pointing to a local checkout/submodule."
            ) from exc
    return documents


def choose_upstream_documents(proposals_dir: Optional[Path]) -> tuple[str, dict[str, str]]:
    if proposals_dir is not None:
        return (f"local checkout at {proposals_dir}", load_local_upstream_documents(proposals_dir))
    if DEFAULT_SUBMODULE_DIR.exists():
        return (
            f"default local checkout at {DEFAULT_SUBMODULE_DIR}",
            load_local_upstream_documents(DEFAULT_SUBMODULE_DIR),
        )
    return ("live tc39/proposals upstream", fetch_remote_upstream_documents())


def build_upstream_index(documents: dict[str, str]) -> dict[str, UpstreamProposalEntry]:
    index: dict[str, UpstreamProposalEntry] = {}
    for source_name, markdown in documents.items():
        for entry in extract_upstream_entries(markdown, source_name):
            existing = index.get(entry.proposal_url)
            if existing is None or stage_rank(entry.stage) > stage_rank(existing.stage):
                index[entry.proposal_url] = entry
    return index


def audit_entries(entries: Sequence[ManifestEntry], upstream_index: dict[str, UpstreamProposalEntry]) -> list[AuditResult]:
    results: list[AuditResult] = []
    missing: list[str] = []
    mismatches: list[str] = []

    for entry in entries:
        upstream = upstream_index.get(entry.proposal_url)
        if upstream is None:
            missing.append(f"- {entry.feature}: {entry.proposal_url}")
            continue
        result = AuditResult(
            feature=entry.feature,
            proposal_url=entry.proposal_url,
            expected_status=entry.expected_status,
            observed_stage=upstream.stage,
            source_name=upstream.source_name,
        )
        results.append(result)
        if result.observed_status != entry.expected_status:
            mismatches.append(
                f"- {entry.feature}: expected {entry.expected_status}, observed {result.observed_stage} in {result.source_name}"
            )

    if missing or mismatches:
        parts: list[str] = []
        if missing:
            parts.append("Missing proposal links in upstream index:\n" + "\n".join(missing))
        if mismatches:
            parts.append("Status mismatches:\n" + "\n".join(mismatches))
        raise UpstreamLookupError("\n\n".join(parts))

    return results


def format_results(source_label: str, results: Iterable[AuditResult]) -> str:
    lines = [f"TC39 verification source: {source_label}"]
    for result in results:
        lines.append(
            f"- {result.feature}: {result.observed_stage} ({result.source_name}) matches expected {result.expected_status}"
        )
    return "\n".join(lines)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Verify ScriptCert's TC39 manifest against tc39/proposals.")
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
        help="Path to the machine-readable TC39 manifest (default: docs/tc39_manifest.json)",
    )
    parser.add_argument(
        "--proposals-dir",
        type=Path,
        default=None,
        help="Path to a local checkout or submodule of github.com/tc39/proposals",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        entries = parse_manifest(args.manifest)
        source_label, documents = choose_upstream_documents(args.proposals_dir)
        index = build_upstream_index(documents)
        results = audit_entries(entries, index)
    except AuditError as exc:
        print(f"TC39 verification failed: {exc}", file=sys.stderr)
        return 1

    print(format_results(source_label, results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


