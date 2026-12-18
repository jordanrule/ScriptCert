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
DEFAULT_COQ_SOURCE = ROOT / "coq" / "JsPearl.v"
DEFAULT_SUBMODULE_DIR = ROOT / "vendor" / "tc39-proposals"
REMOTE_FILES = {
    "README.md": "https://raw.githubusercontent.com/tc39/proposals/main/README.md",
    "stage-0-proposals.md": "https://raw.githubusercontent.com/tc39/proposals/main/stage-0-proposals.md",
    "stage-1-proposals.md": "https://raw.githubusercontent.com/tc39/proposals/main/stage-1-proposals.md",
    "finished-proposals.md": "https://raw.githubusercontent.com/tc39/proposals/main/finished-proposals.md",
    "inactive-proposals.md": "https://raw.githubusercontent.com/tc39/proposals/main/inactive-proposals.md",
}

# A proposal link is a repository root under github.com/tc39 (not, e.g., a tc39/notes/blob/... link).
PROPOSAL_URL_RE = re.compile(r"https://github\.com/tc39/[A-Za-z0-9._-]+/?")
PROPOSAL_URL_FULL_RE = re.compile(r"https://github\.com/tc39/[A-Za-z0-9._-]+")
# `[label]: url` reference-link definitions. Upstream lists proposals as `[Name][label]` table
# cells and puts these definitions at the end of the file, far from the stage heading.
REFERENCE_DEF_RE = re.compile(r"^\s{0,3}\[([^\]]+)\]:\s*<?(\S+?)>?(?:\s+.*)?$")
INLINE_LINK_RE = re.compile(r"\]\(\s*<?(https://github\.com/tc39/[^)\s>]+)>?[^)]*\)")
REFERENCE_LINK_RE = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\[([^\]]*)\]")
# Stages are not only single digits: TC39 has had Stage 2.7 since 2024.
STAGE_HEADING_RE = re.compile(r"\bstage\s+(\d+(?:\.\d+)?)\b", re.IGNORECASE)
STAGE_SOURCE_RE = re.compile(r"stage-(\d+(?:-\d+)?)-proposals\.md$", re.IGNORECASE)

BASELINE_STATUS = "baseline"
STAGE_RANKS = {
    "inactive": 0,
    "stage 0": 1,
    "stage 1": 2,
    "stage 2": 3,
    "stage 2.7": 4,
    "stage 3": 5,
    "finished": 6,
}
VALID_EXPECTED_STATUSES = frozenset(STAGE_RANKS) | {BASELINE_STATUS}

COQ_INDUCTIVE_RE_TEMPLATE = r"Inductive\s+{name}\s*:\s*Type\s*:=(.*?)\.\s*(?:\n|$)"
COQ_CONSTRUCTOR_RE = re.compile(r"\|\s*([A-Za-z_][A-Za-z0-9_']*)\s*:")


@dataclass(frozen=True)
class ManifestEntry:
    feature: str
    proposal_url: Optional[str]
    expected_status: str
    coq_constructors: tuple[str, ...] = ()


@dataclass(frozen=True)
class UpstreamProposalEntry:
    proposal_url: str
    stage: str
    source_name: str
    heading: str


@dataclass(frozen=True)
class AuditResult:
    feature: str
    proposal_url: Optional[str]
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


class CoverageError(AuditError):
    pass


def normalize_url(url: str) -> str:
    return url.strip().rstrip("/")


def normalize_stage(stage: str) -> str:
    return " ".join(stage.strip().lower().split())


def classify_stage(stage: str) -> str:
    """Return the exact, normalized stage label (e.g. ``stage 2.7``, ``finished``)."""
    return normalize_stage(stage)


def stage_from_source_name(source_name: str) -> str:
    normalized = source_name.lower()
    if normalized == "finished-proposals.md":
        return "finished"
    if normalized == "inactive-proposals.md":
        return "inactive"
    match = STAGE_SOURCE_RE.search(normalized)
    if match:
        return f"stage {match.group(1).replace('-', '.')}"
    return ""


def heading_to_stage(heading: str, source_name: str) -> str:
    stage_from_source = stage_from_source_name(source_name)
    if stage_from_source:
        return stage_from_source
    lowered = heading.lower()
    if "finished" in lowered:
        return "finished"
    if "inactive" in lowered:
        return "inactive"
    match = STAGE_HEADING_RE.search(heading)
    if match:
        return f"stage {match.group(1)}"
    return ""


def stage_rank(stage: str) -> int:
    return STAGE_RANKS.get(normalize_stage(stage), -1)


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
        if not isinstance(feature, str) or not isinstance(expected_status, str):
            raise AuditError(f"Manifest entry is missing required string fields: {item!r}")
        if proposal_url is not None and not isinstance(proposal_url, str):
            raise AuditError(f"Manifest proposal_url must be a string or null: {item!r}")
        status = normalize_stage(expected_status)
        if status not in VALID_EXPECTED_STATUSES:
            raise AuditError(
                f"Manifest entry {feature!r} has expected_status {expected_status!r}; "
                f"use one exact value of: {', '.join(sorted(VALID_EXPECTED_STATUSES))}"
            )
        if (status == BASELINE_STATUS) != (proposal_url is None):
            raise AuditError(
                f"Manifest entry {feature!r}: expected_status 'baseline' is used exactly when proposal_url is null"
            )
        constructors = item.get("coq_constructors", [])
        if not isinstance(constructors, list) or not all(isinstance(c, str) for c in constructors):
            raise AuditError(f"Manifest coq_constructors must be a list of strings: {item!r}")
        entries.append(
            ManifestEntry(
                feature=feature,
                proposal_url=normalize_url(proposal_url) if proposal_url is not None else None,
                expected_status=status,
                coq_constructors=tuple(constructors),
            )
        )
    return entries


def collect_reference_definitions(markdown: str) -> dict[str, str]:
    definitions: dict[str, str] = {}
    for line in markdown.splitlines():
        match = REFERENCE_DEF_RE.match(line)
        if match:
            definitions.setdefault(match.group(1).strip().lower(), match.group(2))
    return definitions


def _proposal_urls_in_line(line: str, definitions: dict[str, str]) -> list[str]:
    urls: list[str] = []
    for text, label in REFERENCE_LINK_RE.findall(line):
        target = definitions.get((label or text).strip().lower())
        if target:
            urls.append(target)
    urls.extend(INLINE_LINK_RE.findall(line))
    # Bare URLs (and autolinks) are still accepted for simple documents.
    stripped = INLINE_LINK_RE.sub("]()", line)
    urls.extend(PROPOSAL_URL_RE.findall(stripped))
    proposals: list[str] = []
    for url in urls:
        normalized = normalize_url(url)
        if PROPOSAL_URL_FULL_RE.fullmatch(normalized) and normalized not in proposals:
            proposals.append(normalized)
    return proposals


def extract_upstream_entries(markdown: str, source_name: str) -> list[UpstreamProposalEntry]:
    """Attribute every proposal link to the stage heading under which it is *listed*.

    Reference-link definitions are resolved but never treated as listings themselves, because
    upstream places them at the end of the file (after unrelated headings such as "Contributing").
    """
    definitions = collect_reference_definitions(markdown)
    entries: list[UpstreamProposalEntry] = []
    default_stage = stage_from_source_name(source_name)
    current_heading = ""
    current_stage = default_stage

    for raw_line in markdown.splitlines():
        line = raw_line.strip()
        if line.startswith("#"):
            current_heading = line.lstrip("#").strip()
            current_stage = heading_to_stage(current_heading, source_name) or default_stage
            continue
        if REFERENCE_DEF_RE.match(raw_line):
            continue
        if not current_stage:
            continue
        for url in _proposal_urls_in_line(line, definitions):
            entries.append(
                UpstreamProposalEntry(
                    proposal_url=url,
                    stage=current_stage,
                    source_name=source_name,
                    heading=current_heading or source_name,
                )
            )
    return entries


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
    """Index proposals by URL, keeping the most advanced stage seen.

    Fails if any non-empty upstream document yields no proposals: that means the upstream
    format changed and the audit would otherwise silently miss a whole stage.
    """
    index: dict[str, UpstreamProposalEntry] = {}
    unparsed: list[str] = []
    for source_name, markdown in documents.items():
        extracted = extract_upstream_entries(markdown, source_name)
        if markdown.strip() and not extracted:
            unparsed.append(source_name)
        for entry in extracted:
            existing = index.get(entry.proposal_url)
            if existing is None or stage_rank(entry.stage) > stage_rank(existing.stage):
                index[entry.proposal_url] = entry
    if unparsed:
        raise AuditError(
            "No proposals could be parsed from upstream file(s): "
            + ", ".join(sorted(unparsed))
            + ". The tc39/proposals format may have changed; update src/tc39_audit.py."
        )
    return index


def audit_entries(entries: Sequence[ManifestEntry], upstream_index: dict[str, UpstreamProposalEntry]) -> list[AuditResult]:
    results: list[AuditResult] = []
    missing: list[str] = []
    mismatches: list[str] = []

    for entry in entries:
        if entry.proposal_url is None:
            results.append(
                AuditResult(
                    feature=entry.feature,
                    proposal_url=None,
                    expected_status=entry.expected_status,
                    observed_stage=BASELINE_STATUS,
                    source_name="ECMA-262 baseline",
                )
            )
            continue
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


def strip_coq_comments(source: str) -> str:
    out: list[str] = []
    depth = 0
    i = 0
    while i < len(source):
        if source.startswith("(*", i):
            depth += 1
            i += 2
        elif depth and source.startswith("*)", i):
            depth -= 1
            i += 2
        else:
            if not depth:
                out.append(source[i])
            i += 1
    return "".join(out)


def extract_coq_constructors(source: str, inductive: str = "expr") -> list[str]:
    pattern = re.compile(COQ_INDUCTIVE_RE_TEMPLATE.format(name=re.escape(inductive)), re.DOTALL)
    match = pattern.search(strip_coq_comments(source))
    if match is None:
        raise CoverageError(f"Could not find `Inductive {inductive} : Type :=` in the Coq source")
    constructors = COQ_CONSTRUCTOR_RE.findall(match.group(1))
    if not constructors:
        raise CoverageError(f"`Inductive {inductive}` has no constructors that the audit can read")
    return constructors


def check_coq_coverage(entries: Sequence[ManifestEntry], coq_source: str) -> list[str]:
    """Every source-language constructor in the proof must be traced by exactly one manifest row."""
    constructors = extract_coq_constructors(coq_source)
    owners: dict[str, list[str]] = {}
    for entry in entries:
        for name in entry.coq_constructors:
            owners.setdefault(name, []).append(entry.feature)

    problems: list[str] = []
    for name in constructors:
        claimed = owners.get(name, [])
        if not claimed:
            problems.append(f"- Coq constructor {name} is not traced by any manifest entry")
        elif len(claimed) > 1:
            problems.append(f"- Coq constructor {name} is claimed by several entries: {', '.join(claimed)}")
    for name, features in sorted(owners.items()):
        if name not in constructors:
            problems.append(f"- Manifest entry {', '.join(features)} names {name}, which is not an expr constructor")
    if problems:
        raise CoverageError("Coq/manifest coverage mismatch:\n" + "\n".join(problems))
    return constructors


def format_results(source_label: str, results: Iterable[AuditResult], constructors: Sequence[str] = ()) -> str:
    lines = [f"TC39 verification source: {source_label}"]
    for result in results:
        if result.proposal_url is None:
            lines.append(f"- {result.feature}: baseline ECMAScript (no proposal to track)")
            continue
        lines.append(
            f"- {result.feature}: {result.observed_stage} ({result.source_name}) matches expected {result.expected_status}"
        )
    if constructors:
        lines.append(f"Coq coverage: all {len(constructors)} expr constructors are traced ({', '.join(constructors)})")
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
        "--coq-source",
        type=Path,
        default=DEFAULT_COQ_SOURCE,
        help="Coq proof whose `expr` constructors must all be traced by the manifest (default: coq/JsPearl.v)",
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
        constructors = check_coq_coverage(entries, args.coq_source.read_text(encoding="utf-8"))
        source_label, documents = choose_upstream_documents(args.proposals_dir)
        index = build_upstream_index(documents)
        results = audit_entries(entries, index)
    except AuditError as exc:
        print(f"TC39 verification failed: {exc}", file=sys.stderr)
        return 1

    print(format_results(source_label, results, constructors))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
