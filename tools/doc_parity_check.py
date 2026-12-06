#!/usr/bin/env python3
"""Stage 9 structure, UTF-8 and doc/anchor parity checks.

Mirrors the `.agent-framework` Stage 9 validator for this repository:
  * every tracked text file must be UTF-8 without BOM (JSON must also parse)
  * no HTML or disposable reports committed under docs/
  * every doc item uses `### [TYPE: Slug] | Aliases: ...` immediately followed by
    a `> **1-Line Summary:**` line, with no duplicate [TYPE: Slug] across docs/
  * every `[TYPE: Slug]` cross-link resolves to a header defined in docs/
  * every `Verified By:` field is non-empty
  * every `path/to/file.ext :: symbolName` anchor points at a real file and a
    symbol token that actually appears inside it
  * top-level docs/*.md files stay at or under 250 lines

Run from the repository root:  python tools/doc_parity_check.py
"""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

TYPES = ("FEATURE", "WISHLIST", "SUBSYSTEM", "FLOW", "DECISION", "TRAP")
TEXT_EXTS = {".json", ".md", ".yml", ".yaml", ".ps1", ".toml"}
PLACEHOLDER_PREFIXES = ("src/path/", "path/to/", "tests/feature.test.", "fileA", "fileB")
MAX_TOP_LEVEL_DOC_LINES = 250

DISPOSABLE_RE = re.compile(
    r" - (Local )?CI Failure Report| - (Code|Security|UIUX) Audit", re.IGNORECASE
)
HEADER_RE = re.compile(
    r"^### \[(FEATURE|WISHLIST|SUBSYSTEM|FLOW|DECISION|TRAP): ([^\]]+)\] \| Aliases: .+\S"
)
REF_RE = re.compile(r"\[(FEATURE|WISHLIST|SUBSYSTEM|FLOW|DECISION|TRAP): ([^\]]+)\]")
COLON_ANCHOR_RE = re.compile(
    r"`([^`\n]+?\.[A-Za-z0-9_+-]+)\s*::\s*([A-Za-z_][A-Za-z0-9_.:$]*)`"
    r"|`([^`\n]+?\.[A-Za-z0-9_+-]+)`\s*::\s*`([A-Za-z_][A-Za-z0-9_.:$]*)`"
)
LEGACY_BULLET_RE = re.compile(r"^\s*[-*]\s+`([^`\n]+?\.[A-Za-z0-9_+-]+)`\s*->\s*(.+)$")
BACKTICK_IDENT_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_.:$]*)`")
VERIFIED_BY_RE = re.compile(r"^\s*[-*]\s+\*\*Verified By:\*\*\s*(.*)$")

errors: list[str] = []
warnings: list[str] = []


def tracked_files(root: pathlib.Path) -> list[str]:
    try:
        out = subprocess.run(
            ["git", "ls-files"], cwd=root, capture_output=True, text=True, check=True
        ).stdout
        files = [line for line in out.splitlines() if line.strip()]
        if files:
            return files
    except (OSError, subprocess.CalledProcessError):
        pass
    skip = {".git", "__pycache__", "node_modules", ".venv", "venv", "dist", "build"}
    return [
        p.relative_to(root).as_posix()
        for p in root.rglob("*")
        if p.is_file() and not any(part in skip for part in p.parts)
    ]


def check_encoding_and_reports(root: pathlib.Path, tracked: list[str]) -> None:
    for rel in tracked:
        p = root / rel
        if not p.is_file():
            continue
        if rel.startswith((".ci-logs/", ".ci-report/")) or (
            p.suffix.lower() == ".md" and DISPOSABLE_RE.search(p.name)
        ):
            errors.append(f"Disposable report or CI artifact committed to git: {rel}")
        if rel.startswith("docs/") and p.suffix.lower() in {".html", ".htm"}:
            errors.append(f"HTML file inside docs/ (move visual previews to preview/): {rel}")
        if p.suffix.lower() not in TEXT_EXTS:
            continue
        raw = p.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            errors.append(f"UTF-8 BOM detected (must be UTF-8 without BOM): {rel}")
        try:
            decoded = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            errors.append(f"Invalid UTF-8 encoding in {rel}: {exc}")
            continue
        if p.suffix.lower() == ".json":
            try:
                json.loads(decoded)
            except Exception as exc:  # noqa: BLE001 - report any JSON parse failure
                errors.append(f"Invalid JSON in {rel}: {exc}")


def iter_non_fenced_lines(md_file: pathlib.Path):
    in_fence = False
    lines = md_file.read_text(encoding="utf-8").splitlines()
    for idx, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            yield idx, line, lines


def main() -> int:
    root = pathlib.Path(".")
    tracked = tracked_files(root)
    check_encoding_and_reports(root, tracked)

    docs_dir = root / "docs"
    doc_files = sorted(docs_dir.rglob("*.md")) if docs_dir.is_dir() else []
    defined_ids: dict[str, str] = {}

    # Pass 1: headers, immediate summaries, duplicate slugs, 250-line rule.
    for md_path in doc_files:
        rel = md_path.as_posix()
        raw_lines = md_path.read_text(encoding="utf-8").splitlines()
        if md_path.parent == docs_dir and len(raw_lines) > MAX_TOP_LEVEL_DOC_LINES:
            warnings.append(
                f"{rel} has {len(raw_lines)} lines (>{MAX_TOP_LEVEL_DOC_LINES}); "
                "split details into docs/modules/<topic>.md"
            )
        for idx, line, all_lines in iter_non_fenced_lines(md_path):
            if not line.startswith("### ["):
                continue
            m = HEADER_RE.match(line)
            if not m:
                errors.append(f"{rel}:{idx + 1} invalid doc header format: {line}")
                continue
            tag_id = f"{m.group(1)}: {m.group(2)}"
            if tag_id in defined_ids:
                errors.append(
                    f"{rel}:{idx + 1} duplicate [{tag_id}] (already in {defined_ids[tag_id]})"
                )
            else:
                defined_ids[tag_id] = f"{rel}:{idx + 1}"
            next_line = all_lines[idx + 1] if idx + 1 < len(all_lines) else ""
            if not next_line.startswith("> **1-Line Summary:**"):
                errors.append(
                    f"{rel}:{idx + 2} missing immediate '> **1-Line Summary:**' after header"
                )

    # Pass 2: cross-links, Verified By, anchors.
    scan_targets = list(doc_files)
    agents = root / "AGENTS.md"
    if agents.is_file():
        scan_targets.append(agents)

    file_cache: dict[str, str] = {}

    def check_anchor(src_rel: str, line_no: int, target_rel: str, symbol_expr: str) -> None:
        norm = target_rel.strip().replace("\\", "/")
        if norm.startswith(PLACEHOLDER_PREFIXES) or any(ch in norm for ch in "<>[]*%$"):
            return
        target_path = root / norm
        if not target_path.is_file():
            errors.append(f"{src_rel}:{line_no} anchor file not found: {norm}")
            return
        if norm not in file_cache:
            file_cache[norm] = target_path.read_text(encoding="utf-8", errors="replace")
        body = file_cache[norm]
        for part in [p for p in re.split(r"(?:\.|::)+", symbol_expr.strip()) if p]:
            if part not in body:
                errors.append(
                    f"{src_rel}:{line_no} anchor symbol '{part}' "
                    f"(from '{symbol_expr}') not found in {norm}"
                )

    for md_path in scan_targets:
        rel = md_path.as_posix()
        is_docs = docs_dir.is_dir() and md_path != agents
        for idx, line, _ in iter_non_fenced_lines(md_path):
            if (not is_docs) or not line.startswith("### ["):
                for rm in REF_RE.finditer(line):
                    slug = rm.group(2)
                    tag_id = f"{rm.group(1)}: {slug}"
                    if slug == "Slug" or "<" in slug or (
                        slug.startswith("Descriptive-") and tag_id not in defined_ids
                    ):
                        continue
                    if tag_id not in defined_ids:
                        errors.append(
                            f"{rel}:{idx + 1} broken cross-link [{tag_id}] (not defined in docs/)"
                        )

            vm = VERIFIED_BY_RE.match(line)
            if vm and not vm.group(1).strip():
                errors.append(f"{rel}:{idx + 1} empty 'Verified By:' field")

            for cm in COLON_ANCHOR_RE.finditer(line):
                f_path = cm.group(1) or cm.group(3)
                sym = cm.group(2) or cm.group(4)
                check_anchor(rel, idx + 1, f_path, sym)

            lm = LEGACY_BULLET_RE.match(line)
            if lm:
                f_path = lm.group(1)
                for sm in BACKTICK_IDENT_RE.finditer(lm.group(2)):
                    check_anchor(rel, idx + 1, f_path, sm.group(1))

    for w in warnings:
        print(f"[WARN] {w}")
    if errors:
        print(f"[FAIL] {len(errors)} doc/anchor parity problem(s):")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(
        f"[PASS] {len(doc_files)} doc file(s), {len(defined_ids)} doc item(s), "
        "all headers, links and anchors valid."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
