from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.tc39_audit import (
    DEFAULT_COQ_SOURCE,
    DEFAULT_MANIFEST,
    AuditError,
    CoverageError,
    ManifestEntry,
    UpstreamLookupError,
    audit_entries,
    build_upstream_index,
    check_coq_coverage,
    extract_coq_constructors,
    extract_upstream_entries,
    parse_manifest,
)

# Mirrors the real tc39/proposals README layout: stage tables use reference links whose
# definitions sit at the end of the file, after the unrelated "Contributing" headings.
UPSTREAM_STYLE_README = """
# [ECMAScript](https://github.com/tc39/ecma262) proposals

## Active proposals

### Stage 3

| Proposal | Author | Champion |
|---|---|---|
| [Import Attributes][import-attributes] | Sven | Dan |

### Stage 2.7

| Proposal | Author | Champion |
|---|---|---|
| [ShadowRealm][shadowrealm] | Leo | Caridy |

### Stage 2

| Proposal | Author | Champion | Notes |
|---|---|---|---|
| [`throw` expressions][throw-expressions] | Ron | Ron | <sub>[2024-06][throw-expressions-notes]</sub> |

## Contributing to proposals

### Onboarding proposals

[import-attributes]: https://github.com/tc39/proposal-import-attributes
[shadowrealm]: https://github.com/tc39/proposal-shadowrealm
[throw-expressions]: https://github.com/tc39/proposal-throw-expressions
[throw-expressions-notes]: https://github.com/tc39/notes/blob/HEAD/meetings/2024-06/june-11.md#throw-expressions
"""

STAGE_1_FILE = """
# Stage 1 Proposals

| Proposal | Author |
|---|---|
| [Pattern Matching][matching] | Kat |

[matching]: https://github.com/tc39/proposal-pattern-matching
[matching-notes]: https://github.com/tc39/notes/blob/HEAD/meetings/2022-03/mar-28.md#pattern-matching-for-stage-2
"""

FINISHED_FILE = """
# Finished Proposals
| [Optional Chaining][chaining] | Gabriel | ES2020 |

[chaining]: https://github.com/tc39/proposal-optional-chaining
"""

COQ_FIXTURE = """
(* A comment mentioning | EFake : expr should be ignored. *)
Inductive expr : Type :=
| ENum : Z -> expr
| EAdd : expr -> expr -> expr
| EThrow : expr -> expr.

Inductive instr : Type :=
| IPush : value -> instr.
"""


def stages(entries) -> dict[str, str]:
    return {entry.proposal_url: entry.stage for entry in entries}


class Tc39AuditTests(unittest.TestCase):
    def test_extract_entries_from_split_stage_file(self) -> None:
        entries = extract_upstream_entries(STAGE_1_FILE, "stage-1-proposals.md")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].proposal_url, "https://github.com/tc39/proposal-pattern-matching")
        self.assertEqual(entries[0].stage, "stage 1")

    def test_extract_entries_from_upstream_style_readme(self) -> None:
        found = stages(extract_upstream_entries(UPSTREAM_STYLE_README, "README.md"))
        self.assertEqual(
            found,
            {
                "https://github.com/tc39/proposal-import-attributes": "stage 3",
                "https://github.com/tc39/proposal-shadowrealm": "stage 2.7",
                "https://github.com/tc39/proposal-throw-expressions": "stage 2",
            },
        )

    def test_extract_entries_from_inline_link_readme(self) -> None:
        readme = """
# Proposals
## Stage 2 Proposals
- [Pattern Matching](https://github.com/tc39/proposal-pattern-matching)
## Stage 3 Proposals
- [Import Attributes](https://github.com/tc39/proposal-import-attributes)
"""
        found = stages(extract_upstream_entries(readme, "README.md"))
        self.assertEqual(found["https://github.com/tc39/proposal-pattern-matching"], "stage 2")
        self.assertEqual(found["https://github.com/tc39/proposal-import-attributes"], "stage 3")

    def test_notes_links_are_not_proposals(self) -> None:
        urls = stages(extract_upstream_entries(UPSTREAM_STYLE_README, "README.md"))
        self.assertFalse(any("/notes" in url for url in urls))

    def test_extract_entries_from_finished_proposals(self) -> None:
        entries = extract_upstream_entries(FINISHED_FILE, "finished-proposals.md")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].stage, "finished")

    def test_unparseable_upstream_document_fails_loudly(self) -> None:
        with self.assertRaises(AuditError):
            build_upstream_index({"README.md": "# Proposals\n\nNothing parseable here.\n"})

    def test_manifest_audit_against_local_checkout_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            manifest_path = Path(temp_dir) / "manifest.json"
            manifest_path.write_text(
                """
[
  {"feature": "Arithmetic", "proposal_url": null, "expected_status": "baseline"},
  {"feature": "Optional chaining", "proposal_url": "https://github.com/tc39/proposal-optional-chaining",
   "expected_status": "finished"},
  {"feature": "Pattern matching", "proposal_url": "https://github.com/tc39/proposal-pattern-matching/",
   "expected_status": "Stage 1"},
  {"feature": "throw expressions", "proposal_url": "https://github.com/tc39/proposal-throw-expressions",
   "expected_status": "stage 2"}
]
""",
                encoding="utf-8",
            )
            manifest = parse_manifest(manifest_path)

        index = build_upstream_index(
            {
                "README.md": UPSTREAM_STYLE_README,
                "stage-1-proposals.md": STAGE_1_FILE,
                "finished-proposals.md": FINISHED_FILE,
            }
        )
        results = audit_entries(manifest, index)
        statuses = {result.feature: result.observed_status for result in results}
        self.assertEqual(
            statuses,
            {
                "Arithmetic": "baseline",
                "Optional chaining": "finished",
                "Pattern matching": "stage 1",
                "throw expressions": "stage 2",
            },
        )

    def test_stage_advance_is_reported_as_mismatch(self) -> None:
        # Pattern matching advancing to Stage 2 must not pass as "still a proposal".
        readme = UPSTREAM_STYLE_README.replace(
            "| [`throw` expressions][throw-expressions] | Ron | Ron | <sub>[2024-06][throw-expressions-notes]</sub> |",
            "| [Pattern Matching][matching] | Kat | Kat | |",
        ) + "[matching]: https://github.com/tc39/proposal-pattern-matching\n"
        index = build_upstream_index({"README.md": readme, "stage-1-proposals.md": STAGE_1_FILE})
        entry = ManifestEntry("Pattern matching", "https://github.com/tc39/proposal-pattern-matching", "stage 1")
        with self.assertRaises(UpstreamLookupError) as ctx:
            audit_entries([entry], index)
        self.assertIn("observed stage 2", str(ctx.exception))

    def test_stage_2_point_7_is_distinct_from_stage_2(self) -> None:
        index = build_upstream_index({"README.md": UPSTREAM_STYLE_README})
        entry = ManifestEntry("ShadowRealm", "https://github.com/tc39/proposal-shadowrealm", "stage 2")
        with self.assertRaises(UpstreamLookupError):
            audit_entries([entry], index)

    def test_missing_proposal_is_reported(self) -> None:
        index = build_upstream_index({"finished-proposals.md": FINISHED_FILE})
        entry = ManifestEntry("throw expressions", "https://github.com/tc39/proposal-throw-expressions", "stage 2")
        with self.assertRaises(UpstreamLookupError) as ctx:
            audit_entries([entry], index)
        self.assertIn("Missing proposal links", str(ctx.exception))

    def test_manifest_rejects_coarse_or_inconsistent_statuses(self) -> None:
        bad_manifests = [
            '[{"feature": "PM", "proposal_url": "https://github.com/tc39/proposal-pattern-matching", "expected_status": "proposal"}]',
            '[{"feature": "Arith", "proposal_url": "https://github.com/tc39/proposal-x", "expected_status": "baseline"}]',
            '[{"feature": "PM", "proposal_url": null, "expected_status": "stage 1"}]',
        ]
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "manifest.json"
            for text in bad_manifests:
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(AuditError, msg=text):
                    parse_manifest(path)

    def test_build_upstream_index_prefers_finished_over_stage_entries(self) -> None:
        stage_3 = """
# Stage 3 Proposals
- [Optional Chaining](https://github.com/tc39/proposal-optional-chaining)
"""
        index = build_upstream_index({"stage-3-proposals.md": stage_3, "finished-proposals.md": FINISHED_FILE})
        self.assertEqual(index["https://github.com/tc39/proposal-optional-chaining"].stage, "finished")

    def test_extract_coq_constructors_ignores_comments_and_other_types(self) -> None:
        self.assertEqual(extract_coq_constructors(COQ_FIXTURE), ["ENum", "EAdd", "EThrow"])

    def test_coverage_reports_untraced_unknown_and_duplicate_constructors(self) -> None:
        entries = [
            ManifestEntry("Arithmetic", None, "baseline", ("ENum", "EAdd")),
            ManifestEntry("Dup", None, "baseline", ("EAdd", "EGone")),
        ]
        with self.assertRaises(CoverageError) as ctx:
            check_coq_coverage(entries, COQ_FIXTURE)
        message = str(ctx.exception)
        self.assertIn("EThrow is not traced", message)
        self.assertIn("EAdd is claimed by several entries", message)
        self.assertIn("EGone", message)

    def test_repository_manifest_traces_every_proof_constructor(self) -> None:
        entries = parse_manifest(DEFAULT_MANIFEST)
        constructors = check_coq_coverage(entries, DEFAULT_COQ_SOURCE.read_text(encoding="utf-8"))
        self.assertIn("EThrow", constructors)
        throw_rows = [entry for entry in entries if "EThrow" in entry.coq_constructors]
        self.assertEqual(throw_rows[0].proposal_url, "https://github.com/tc39/proposal-throw-expressions")


if __name__ == "__main__":
    unittest.main()
