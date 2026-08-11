from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.tc39_audit import audit_entries, build_upstream_index, extract_upstream_entries, parse_manifest


class Tc39AuditTests(unittest.TestCase):
    def test_extract_entries_from_split_stage_file(self) -> None:
        stage_1 = """
# Stage 1 Proposals
[matching]: https://github.com/tc39/proposal-pattern-matching

- [Pattern matching][matching]
"""
        entries = extract_upstream_entries(stage_1, "stage-1-proposals.md")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].proposal_url, "https://github.com/tc39/proposal-pattern-matching")
        self.assertEqual(entries[0].stage, "stage 1")

    def test_extract_entries_from_stage_readme(self) -> None:
        readme = """
# Proposals
## Stage 2 Proposals
- [Pattern Matching](https://github.com/tc39/proposal-pattern-matching)
## Stage 3 Proposals
- [Import Attributes](https://github.com/tc39/proposal-import-attributes)
"""
        entries = extract_upstream_entries(readme, "README.md")
        stages = {entry.proposal_url: entry.stage for entry in entries}
        self.assertEqual(stages["https://github.com/tc39/proposal-pattern-matching"], "stage 2")
        self.assertEqual(stages["https://github.com/tc39/proposal-import-attributes"], "stage 3")

    def test_extract_entries_from_finished_proposals(self) -> None:
        finished = """
# Finished Proposals
- [Optional Chaining](https://github.com/tc39/proposal-optional-chaining)
"""
        entries = extract_upstream_entries(finished, "finished-proposals.md")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].stage, "finished")

    def test_manifest_audit_against_local_checkout_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest_path = root / "manifest.json"
            stage_1_path = root / "stage-1-proposals.md"
            finished_path = root / "finished-proposals.md"

            manifest_path.write_text(
                """
[
  {
    "feature": "Optional chaining",
    "proposal_url": "https://github.com/tc39/proposal-optional-chaining",
    "expected_status": "finished"
  },
  {
    "feature": "Pattern matching",
    "proposal_url": "https://github.com/tc39/proposal-pattern-matching",
    "expected_status": "proposal"
  }
]
""".strip(),
                encoding="utf-8",
            )
            stage_1_path.write_text(
                """
# Stage 1 Proposals
- [Pattern Matching](https://github.com/tc39/proposal-pattern-matching)
""".strip(),
                encoding="utf-8",
            )
            finished_path.write_text(
                """
# Finished Proposals
- [Optional Chaining](https://github.com/tc39/proposal-optional-chaining)
""".strip(),
                encoding="utf-8",
            )

            manifest = parse_manifest(manifest_path)
            index = build_upstream_index(
                {
                    "stage-1-proposals.md": stage_1_path.read_text(encoding="utf-8"),
                    "finished-proposals.md": finished_path.read_text(encoding="utf-8"),
                }
            )
            results = audit_entries(manifest, index)

        self.assertEqual(len(results), 2)
        statuses = {result.feature: result.observed_status for result in results}
        self.assertEqual(statuses["Optional chaining"], "finished")
        self.assertEqual(statuses["Pattern matching"], "proposal")

    def test_build_upstream_index_prefers_finished_over_stage_entries(self) -> None:
        stage_3 = """
# Stage 3 Proposals
- [Optional Chaining](https://github.com/tc39/proposal-optional-chaining)
"""
        finished = """
# Finished Proposals
- [Optional Chaining](https://github.com/tc39/proposal-optional-chaining)
"""
        index = build_upstream_index(
            {
                "stage-3-proposals.md": stage_3,
                "finished-proposals.md": finished,
            }
        )
        self.assertEqual(index["https://github.com/tc39/proposal-optional-chaining"].stage, "finished")


if __name__ == "__main__":
    unittest.main()

