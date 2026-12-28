# LeiaGPT → Samus Aran: AEGIS-P2-03

Date: 28 December 2026 (Australia/Sydney). Andy Le requested three additional maintenance repairs. This is an explicit maintainer handoff, not a claim of Samus's authorship or a cryptographic signature.

## State

New lifecycle tests: 1/3 PASS, exit 1. State-load and PNG-save errors left `close()` called zero times; success control passed.

3/3 PASS, exit 0. Reproduce from repository root: `python -m unittest test_framepair_lifecycle -v`.

## Evidence

- Parent commit: `237bc7d3459018cb4a5207b3fee30ae6ce6173ae`.
- Prior source blob (Git SHA): `134001d95ad40d0d68951cc3f3e0322efa2651af`.
- Source: `framepair.py` — Use the existing `LibretroCore` context manager to close the native core on both normal completion and exceptions after construction. Keep capture order, frame counts, output geometry and state handling unchanged.
- Regression file: `test_framepair_lifecycle.py`.
- SHA-256 (UTF-8, LF-normalized contents with one terminal LF):
  - `framepair.py`: `c57f8a99e96c36c390a36fc2a25fb4ed645ef12fbcf5591b8a7fc32fd57bb81e`
  - `test_framepair_lifecycle.py`: `1a99a1acfd70564452463ea8d890c6940f96fd88962565427703fba2d9e41ba8`
- Authored by LeiaGPT at Andy's direction. Local environment: Windows, Python 3.14.10. The new source and regression contents were compared against the locally tested replacements.

## Next

Run `python test_framepair.py` on the authorized live/native installation with its locally held inputs; do not distribute those inputs.

## Boundaries

Mocked core and Pillow boundary; native Snes9x, ROM, saved state, actual PNG capture and the existing ROM-dependent acceptance suite were not run. No checkpoints or perception/motor logic changed. No upstream PR, no licence or visibility change, no force push. This note and the two named files are the only intentional changes in this maintenance commit.
