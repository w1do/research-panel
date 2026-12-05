"""Snapshot diff calculation."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.models.run import Run
from research_panel.models.snapshot import Snapshot
from research_panel.repositories.snapshot import SnapshotRepository
from research_panel.schemas.monitoring import (
    DiffSummary,
    KeywordDiff,
    MetaChange,
    MonitoringDiffPayload,
    PositionDiff,
    SerpDiffItem,
)

MAX_LIST_ITEMS = 200


def build_diff(
    prev_data: Mapping[str, Any] | None,
    curr_data: Mapping[str, Any],
    own_domain: str | None,
    competitor_domains: Collection[str],
) -> MonitoringDiffPayload:
    """Compare two snapshot payloads and return the monitoring diff."""
    if prev_data is None:
        return MonitoringDiffPayload(baseline=True, has_changes=False)

    prev_entries = _entries(prev_data)
    curr_entries = _entries(curr_data)
    prev_serp = _serp(prev_data)
    curr_serp = _serp(curr_data)

    positions = _positions(prev_entries, curr_entries, own_domain, competitor_domains)
    summary = DiffSummary(
        improved=sum(1 for item in positions if item.delta is not None and item.delta > 0),
        declined=sum(1 for item in positions if item.delta is not None and item.delta < 0),
        unchanged=sum(1 for item in positions if item.delta is not None and item.delta == 0),
        entered=len(set(curr_entries) - set(prev_entries)),
        left=len(set(prev_entries) - set(curr_entries)),
    )
    meta_changes = _meta_changes(prev_entries, curr_entries)
    summary.meta_changed = len(meta_changes)

    serp_entered = _serp_diff(prev_serp, curr_serp, entered=True)
    serp_left = _serp_diff(prev_serp, curr_serp, entered=False)
    new_keywords = _keyword_diff(prev_data, curr_data, added=True)
    lost_keywords = _keyword_diff(prev_data, curr_data, added=False)
    summary.new_keywords = len(new_keywords)
    summary.lost_keywords = len(lost_keywords)

    has_changes = any(
        (
            summary.improved,
            summary.declined,
            summary.entered,
            summary.left,
            summary.meta_changed,
            summary.new_keywords,
            summary.lost_keywords,
        )
    )
    return MonitoringDiffPayload(
        baseline=False,
        has_changes=has_changes,
        summary=summary,
        positions=positions[:MAX_LIST_ITEMS],
        serp_entered=serp_entered[:MAX_LIST_ITEMS],
        serp_left=serp_left[:MAX_LIST_ITEMS],
        meta_changes=meta_changes[:MAX_LIST_ITEMS],
        new_keywords=new_keywords[:MAX_LIST_ITEMS],
        lost_keywords=lost_keywords[:MAX_LIST_ITEMS],
    )


def own_domain_from(data: Mapping[str, Any]) -> str | None:
    """Return the own domain stored in a snapshot."""
    own = data.get("own")
    if isinstance(own, Mapping) and own.get("domain"):
        return str(own["domain"])
    return None


def competitor_domains_from(data: Mapping[str, Any]) -> set[str]:
    """Return competitor domains stored in a snapshot."""
    domains: set[str] = set()
    for entry in data.get("competitors") or []:
        if isinstance(entry, Mapping) and entry.get("domain"):
            domains.add(str(entry["domain"]))
    return domains


class DiffService:
    """Builds and persists diffs against the previous snapshot."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._snapshots = SnapshotRepository(session)

    async def previous(
        self,
        snapshot: Snapshot,
        run: Run,
        query_text: str | None,
    ) -> tuple[Snapshot, Run] | None:
        """Find the snapshot this one should be compared with."""
        return await self._snapshots.previous_for(
            project_id=snapshot.project_id,
            query_id=run.query_id,
            query_text=query_text,
            before_created_at=snapshot.created_at,
            before_id=snapshot.id,
        )

    async def ensure(
        self,
        snapshot: Snapshot,
        run: Run,
        query_text: str | None,
        own_domain: str | None,
        competitor_domains: Collection[str],
    ) -> MonitoringDiffPayload:
        """Return the stored diff, computing and attaching it when missing."""
        if snapshot.diff:
            return MonitoringDiffPayload.model_validate(snapshot.diff)
        previous = await self.previous(snapshot, run, query_text)
        payload = build_diff(
            previous[0].data if previous else None,
            snapshot.data,
            own_domain,
            competitor_domains,
        )
        snapshot.diff = payload.model_dump()
        return payload


def _entries(data: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}
    for entry in data.get("competitors") or []:
        if isinstance(entry, Mapping) and entry.get("domain"):
            result[str(entry["domain"])] = entry
    own = data.get("own")
    if isinstance(own, Mapping) and own.get("domain"):
        result[str(own["domain"])] = own
    return result


def _serp(data: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}
    serp = data.get("serp")
    if not isinstance(serp, Mapping):
        return result
    for item in serp.get("organic") or []:
        if isinstance(item, Mapping) and item.get("domain"):
            result[str(item["domain"])] = item
    return result


def _positions(
    prev: Mapping[str, Mapping[str, Any]],
    curr: Mapping[str, Mapping[str, Any]],
    own_domain: str | None,
    competitor_domains: Collection[str],
) -> list[PositionDiff]:
    items: list[PositionDiff] = []
    for domain in set(prev) | set(curr):
        before = _int((prev.get(domain) or {}).get("position"))
        after = _int((curr.get(domain) or {}).get("position"))
        url = _str((curr.get(domain) or {}).get("url")) or _str((prev.get(domain) or {}).get("url"))
        items.append(
            PositionDiff(
                domain=domain,
                url=url,
                before=before,
                after=after,
                delta=before - after if before is not None and after is not None else None,
                is_own=domain == own_domain,
                is_competitor=domain in competitor_domains,
            )
        )
    items.sort(
        key=lambda item: (
            0 if item.is_own else 1,
            item.after is None,
            item.after if item.after is not None else 0,
            item.domain,
        )
    )
    return items


def _meta_changes(
    prev: Mapping[str, Mapping[str, Any]],
    curr: Mapping[str, Mapping[str, Any]],
) -> list[MetaChange]:
    changes: list[MetaChange] = []
    for domain in sorted(set(prev) & set(curr)):
        before_entry = prev[domain]
        after_entry = curr[domain]
        url = _str(after_entry.get("url")) or _str(before_entry.get("url"))
        for field in ("title", "description", "h1"):
            before = _meta_value(before_entry, field)
            after = _meta_value(after_entry, field)
            if before == after:
                continue
            changes.append(
                MetaChange(
                    domain=domain,
                    url=url,
                    field=field,
                    before=before,
                    after=after,
                )
            )
    return changes


def _meta_value(entry: Mapping[str, Any], field: str) -> str | None:
    meta = entry.get("meta")
    value = _str(meta.get(field)) if isinstance(meta, Mapping) else None
    if value is None and field in {"title", "description"}:
        value = _str(entry.get(field))
    return value


def _serp_diff(
    prev: Mapping[str, Mapping[str, Any]],
    curr: Mapping[str, Mapping[str, Any]],
    *,
    entered: bool,
) -> list[SerpDiffItem]:
    source = curr if entered else prev
    other = prev if entered else curr
    items = [
        SerpDiffItem(
            domain=domain,
            url=_str(item.get("url")),
            position=_int(item.get("position")),
            title=_str(item.get("title")),
        )
        for domain, item in source.items()
        if domain not in other
    ]
    items.sort(key=lambda item: (item.position is None, item.position or 0, item.domain))
    return items


def _keyword_diff(
    prev_data: Mapping[str, Any],
    curr_data: Mapping[str, Any],
    *,
    added: bool,
) -> list[KeywordDiff]:
    prev_keywords = _keywords(prev_data)
    curr_keywords = _keywords(curr_data)
    source, other = (curr_keywords, prev_keywords) if added else (prev_keywords, curr_keywords)
    items: list[KeywordDiff] = []
    for normalized, item in source.items():
        if normalized in other:
            continue
        covered = item.get("covered_by") or []
        domain = None
        if isinstance(covered, list) and covered and isinstance(covered[0], Mapping):
            domain = _str(covered[0].get("domain"))
        items.append(
            KeywordDiff(
                keyword=_str(item.get("keyword")) or normalized,
                domain=domain,
                volume=_int(item.get("volume")),
                position=_int(item.get("best_position")),
            )
        )
    items.sort(key=lambda item: (-(item.volume or 0), item.keyword))
    return items


def _keywords(data: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}
    for item in data.get("keywords_union") or []:
        if not isinstance(item, Mapping):
            continue
        keyword = _str(item.get("keyword"))
        if keyword is None:
            continue
        result[keyword.strip().lower()] = item
    return result


def _int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
