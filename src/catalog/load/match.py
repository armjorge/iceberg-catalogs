"""Match file headers to one rule version."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from catalog.load.read import ReadError, scan_version
from catalog.load.rules import DatasetRule, LayoutVersion
from catalog.load.text import normalize_header


@dataclass
class MatchResult:
    version: str | None
    unknown_headers: list[str] = field(default_factory=list)
    missing_required: list[str] = field(default_factory=list)
    reason: str | None = None
    mapping: dict[str, int] = field(default_factory=dict)
    sheet: str | None = None
    header_row: int = 1
    row_count: int = 0


def _header_map(version: LayoutVersion, trim: bool) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for column in version.columns:
        for header in column.headers:
            mapping[normalize_header(header, trim=trim)] = column.name
    return mapping


def header_problem(
    headers: list[str],
    version: LayoutVersion,
    trim: bool,
    rows: list[list[object]] | None = None,
) -> str | None:
    seen_exact: dict[str, int] = {}
    seen_norm: dict[str, str] = {}
    mapped_columns: dict[str, str] = {}
    known = _header_map(version, trim)
    empty_indexes: list[int] = []
    for index, header in enumerate(headers):
        raw = "" if header is None else str(header)
        if raw.strip() == "":
            empty_indexes.append(index)
            continue
        if raw in seen_exact:
            return f"two headers are identical: {raw!r}"
        seen_exact[raw] = index
        key = normalize_header(raw, trim=trim)
        if key in seen_norm and seen_norm[key] != raw:
            return f"two headers become the same name: {seen_norm[key]!r} and {raw!r}"
        seen_norm[key] = raw
        column = known.get(key)
        if column:
            if column in mapped_columns and mapped_columns[column] != raw:
                return (
                    f"two headers go to the same column {column}: "
                    f"{mapped_columns[column]!r} and {raw!r}"
                )
            mapped_columns[column] = raw
    if rows:
        width = len(headers)
        for row in rows:
            for index in empty_indexes:
                if index < len(row) and row[index] not in (None, ""):
                    return f"a column with no header has data"
            if len(row) > width and any(cell not in (None, "") for cell in row[width:]):
                return "a column with no header has data"
    return None


def _score(rule: DatasetRule, version: LayoutVersion, headers: list[str]) -> MatchResult:
    trim = rule.ignore_case_and_trim
    known = _header_map(version, trim)
    mapping: dict[str, int] = {}
    unknown: list[str] = []
    for index, header in enumerate(headers):
        if str(header).strip() == "":
            continue
        key = normalize_header(header, trim=trim)
        column = known.get(key)
        if column is None:
            unknown.append(str(header).strip() if trim else str(header))
            continue
        mapping[column] = index
    missing = [column.name for column in version.columns if not column.optional and column.name not in mapping]
    matched = not unknown and not missing
    return MatchResult(
        version=version.id if matched else None,
        unknown_headers=unknown,
        missing_required=missing,
        mapping=mapping if matched else {},
        header_row=version.header_row,
    )


def _reason_from_scores(scores: list[MatchResult]) -> MatchResult:
    closest_unknown = scores[0].unknown_headers if scores else []
    closest_missing = scores[0].missing_required if scores else []
    if scores:
        best = min(scores, key=lambda item: (len(item.unknown_headers) + len(item.missing_required)))
        closest_unknown = best.unknown_headers
        closest_missing = best.missing_required
    reason = "matches no version"
    if closest_unknown:
        reason += ". Unknown headers: " + ", ".join(closest_unknown)
    if closest_missing:
        reason += ". Missing required: " + ", ".join(closest_missing)
    return MatchResult(
        version=None,
        unknown_headers=closest_unknown,
        missing_required=closest_missing,
        reason=reason,
    )


def match_file(rule: DatasetRule, headers: list[str], rows: list[list[object]] | None = None) -> MatchResult:
    scores: list[MatchResult] = []
    for version in rule.versions:
        problem = header_problem(headers, version, rule.ignore_case_and_trim, rows)
        if problem:
            return MatchResult(version=None, reason=problem)
        scores.append(_score(rule, version, headers))
    matched = [item for item in scores if item.version]
    if len(matched) == 1:
        return matched[0]
    if len(matched) > 1:
        names = ", ".join(item.version or "" for item in matched)
        return MatchResult(version=None, reason=f"matches more than one version: {names}")
    return _reason_from_scores(scores)


def match_path(path: Path, rule: DatasetRule) -> MatchResult:
    scores: list[MatchResult] = []
    sheet_errors: list[str] = []
    usable = 0
    scanned: dict[tuple[tuple[str, ...], int], tuple[list[str], int, list[list[object]]]] = {}
    for version in rule.versions:
        key = (tuple(version.sheets), version.header_row)
        try:
            if key not in scanned:
                scanned[key] = scan_version(path, version)
            headers, count, rows = scanned[key]
        except ReadError as exc:
            sheet_errors.append(str(exc))
            continue
        usable += 1
        problem = header_problem(headers, version, rule.ignore_case_and_trim, rows)
        if problem:
            return MatchResult(version=None, reason=problem)
        result = _score(rule, version, headers)
        result.row_count = count
        scores.append(result)
    if usable == 0:
        reason = sheet_errors[0] if sheet_errors else f"{path.name} matches no version"
        return MatchResult(version=None, reason=reason)
    matched = [item for item in scores if item.version]
    if len(matched) == 1:
        return matched[0]
    if len(matched) > 1:
        names = ", ".join(item.version or "" for item in matched)
        return MatchResult(version=None, reason=f"matches more than one version: {names}")
    return _reason_from_scores(scores)
