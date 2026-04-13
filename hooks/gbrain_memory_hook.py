"""
gbrain_memory_hook.py — GBrain-style memory ingestion for MMS events.

Attaches to mms_events.py emit_event() and writes lightweight preference
signals into a user-level JSON store. This is NOT for raw event logging;
it is for extracting *actionable patterns* (model-task affinities,
fallback chains, etc.) that may later inform the user profile.

Design constraints:
- non-blocking (uses a daemon thread)
- does NOT touch protected core files like mms_core.py
- zero external service dependencies
"""

import getpass
import json
import math
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

# User-level GBrain storage (mirrors hive/user-profile-store.ts layout)
PROFILE_DIR = Path.home() / ".config" / "gbrain"
MMS_SIGNAL_PATH = PROFILE_DIR / "mms-signals.json"
USER_PROFILE_PATH = PROFILE_DIR / "user-profile.json"
_LOCK = threading.Lock()

# Only these event types carry preference-relevant signals
_SIGNAL_TYPES = {"fallback", "done", "failed"}
_DECAY_HALF_LIFE_MS = 7 * 24 * 60 * 60 * 1000
_MAX_AGE_MS = 30 * 24 * 60 * 60 * 1000
_MIN_CONFIDENCE = 0.35

_PROFILE_PATTERNS = [
    (
        "communication_style",
        re.compile(r"\b(terse|concise|brief|short responses?)\b", re.IGNORECASE),
        "prefers terse responses",
        0.9,
    ),
    (
        "communication_style",
        re.compile(r"\b(detailed|step-by-step|thorough)\b", re.IGNORECASE),
        "prefers detailed responses",
        0.9,
    ),
    (
        "special_habit",
        re.compile(r"\b(worktree|use a worktree)\b", re.IGNORECASE),
        "prefers worktree workflow",
        0.75,
    ),
    (
        "special_habit",
        re.compile(r"\b(plan first|planning first|before coding plan)\b", re.IGNORECASE),
        "prefers planning before execution",
        0.75,
    ),
    (
        "special_habit",
        re.compile(r"\b(named exports?)\b", re.IGNORECASE),
        "prefers named exports",
        0.75,
    ),
    (
        "special_habit",
        re.compile(r"\brtk\b", re.IGNORECASE),
        "uses rtk workflow",
        0.7,
    ),
    (
        "tech_stack",
        re.compile(r"\btypescript\b", re.IGNORECASE),
        "favors TypeScript",
        0.65,
    ),
    (
        "tech_stack",
        re.compile(r"\bpython\b", re.IGNORECASE),
        "favors Python",
        0.65,
    ),
    (
        "tech_stack",
        re.compile(r"\breact\b", re.IGNORECASE),
        "favors React",
        0.65,
    ),
]


def _ensure_dir():
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write_json(path: Path, data: dict):
    _ensure_dir()
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _load_signals() -> dict:
    _ensure_dir()
    if not MMS_SIGNAL_PATH.is_file():
        return {"signals": [], "generated_at": _iso_now()}
    try:
        with MMS_SIGNAL_PATH.open("r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict) and "signals" in data:
                return data
    except (json.JSONDecodeError, OSError):
        pass
    return {"signals": [], "generated_at": _iso_now()}


def _save_signals(data: dict):
    _atomic_write_json(MMS_SIGNAL_PATH, data)


def _default_profile_store() -> dict:
    return {
        "user_id": os.environ.get("GBRAIN_USER_ID") or getpass.getuser() or "default",
        "entries": [],
        "generated_at": _iso_now(),
    }


def _load_user_profile() -> dict:
    _ensure_dir()
    if not USER_PROFILE_PATH.is_file():
        return _default_profile_store()
    try:
        with USER_PROFILE_PATH.open("r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("entries"), list):
                return data
    except (json.JSONDecodeError, OSError):
        pass
    return _default_profile_store()


def _save_user_profile(store: dict):
    _atomic_write_json(USER_PROFILE_PATH, store)


def _decay_weight(ts: str, now_ms: float) -> float:
    try:
        age = now_ms - datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp() * 1000
    except ValueError:
        return 0
    if age < 0:
        return 1.0
    if age > _MAX_AGE_MS:
        return 0.0
    return math.pow(0.5, age / _DECAY_HALF_LIFE_MS)


def _compute_recency(evidence: list[dict], now_ms: float) -> float:
    if not evidence:
        return 0.0
    weights = [_decay_weight(item.get("observed_at", ""), now_ms) for item in evidence]
    return min(sum(weights) / len(weights), 1.0)


def _compute_confidence(evidence: list[dict]) -> float:
    if not evidence:
        return 0.0
    count = len(evidence)
    unique_runs = len({item.get("source_run_id") for item in evidence})
    avg_weight = sum(float(item.get("weight", 0)) for item in evidence) / count
    count_score = min(count / 3, 1.0)
    diversity_score = min(unique_runs / 2, 1.0)
    return count_score * 0.4 + diversity_score * 0.3 + avg_weight * 0.3


def _similarity_score(a: str, b: str) -> float:
    a_words = set(a.lower().split())
    b_words = set(b.lower().split())
    union = a_words | b_words
    if not union:
        return 0.0
    return len(a_words & b_words) / len(union)


def _refresh_profile_freshness(store: dict) -> dict:
    now_ms = datetime.now(timezone.utc).timestamp() * 1000
    refreshed = []
    for entry in store.get("entries", []):
        evidence = entry.get("evidence", [])
        recency = _compute_recency(evidence, now_ms)
        try:
            updated_ms = datetime.fromisoformat(entry.get("updated_at", "").replace("Z", "+00:00")).timestamp() * 1000
        except ValueError:
            updated_ms = 0
        stale = (now_ms - updated_ms) > _MAX_AGE_MS or recency < 0.1
        active = not stale and entry.get("confidence", 0) >= _MIN_CONFIDENCE
        entry["recency"] = recency
        entry["stale"] = stale
        entry["active"] = active
        if active or not stale:
            refreshed.append(entry)
    store["entries"] = refreshed
    store["generated_at"] = _iso_now()
    return store


def _upsert_user_profile(store: dict, update: dict) -> dict | None:
    now = _iso_now()
    existing = next(
        (
            entry for entry in store.get("entries", [])
            if entry.get("active")
            and entry.get("dimension") == update["dimension"]
            and _similarity_score(entry.get("summary", ""), update["summary"]) > 0.7
        ),
        None,
    )

    if existing:
        new_evidence = [
            item for item in update["evidence"]
            if not any(
                old.get("source_run_id") == item.get("source_run_id")
                and old.get("signal") == item.get("signal")
                for old in existing.get("evidence", [])
            )
        ]
        if not new_evidence:
            existing["updated_at"] = now
            return existing
        existing.setdefault("evidence", []).extend(new_evidence)
        existing["updated_at"] = now
        existing["confidence"] = _compute_confidence(existing["evidence"])
        existing["recency"] = _compute_recency(
            existing["evidence"],
            datetime.now(timezone.utc).timestamp() * 1000,
        )
        existing["stale"] = existing["recency"] < 0.1
        existing["active"] = not existing["stale"] and existing["confidence"] >= _MIN_CONFIDENCE
        if update.get("detail") and not existing.get("detail"):
            existing["detail"] = update["detail"]
        return existing

    confidence = _compute_confidence(update["evidence"])
    if confidence < _MIN_CONFIDENCE:
        return None

    entry = {
        "dimension": update["dimension"],
        "summary": update["summary"],
        "detail": update.get("detail"),
        "confidence": confidence,
        "recency": _compute_recency(update["evidence"], datetime.now(timezone.utc).timestamp() * 1000),
        "active": True,
        "stale": False,
        "evidence": update["evidence"],
        "created_at": now,
        "updated_at": now,
    }
    store.setdefault("entries", []).append(entry)
    return entry


def _extract_profile_updates(event: dict) -> list[dict]:
    event_type = event.get("type")
    note = (event.get("note") or "").strip()
    observed_at = event.get("at") or _iso_now()
    signal = f"{event_type}:{note}" if note else str(event_type or "unknown")
    source_run_id = event.get("run_id") or f"mms-{observed_at}"
    updates = []

    for dimension, pattern, summary, weight in _PROFILE_PATTERNS:
        if note and pattern.search(note):
            updates.append({
                "dimension": dimension,
                "summary": summary,
                "detail": note,
                "evidence": [{
                    "source_run_id": source_run_id,
                    "signal": signal,
                    "weight": weight,
                    "observed_at": observed_at,
                }],
            })

    task_id = (event.get("task_id") or "").strip()
    if task_id and event_type == "done":
        updates.append({
            "dimension": "focus_project",
            "summary": f"focused on {task_id}",
            "detail": f"Observed via MMS {event_type} event",
            "evidence": [{
                "source_run_id": source_run_id,
                "signal": signal,
                "weight": 0.45,
                "observed_at": observed_at,
            }],
        })

    if event_type in {"failed", "fallback"} and note:
        updates.append({
            "dimension": "recent_blocker",
            "summary": f"recent blocker around {note[:80]}",
            "detail": note,
            "evidence": [{
                "source_run_id": source_run_id,
                "signal": signal,
                "weight": 0.45 if event_type == "fallback" else 0.55,
                "observed_at": observed_at,
            }],
        })

    return updates


def _append_signal(event: dict):
    event_type = event.get("type")
    if event_type not in _SIGNAL_TYPES:
        return

    signal = {
        "type": event_type,
        "model": event.get("model"),
        "run_id": event.get("run_id"),
        "task_id": event.get("task_id"),
        "note": event.get("note"),
        "observed_at": event.get("at") or _iso_now(),
    }

    with _LOCK:
        data = _load_signals()
        data["signals"].append(signal)
        data["signals"] = data["signals"][-500:]
        data["generated_at"] = _iso_now()
        _save_signals(data)

        updates = _extract_profile_updates(event)
        if not updates:
            return
        store = _refresh_profile_freshness(_load_user_profile())
        changed = False
        for update in updates:
            if _upsert_user_profile(store, update):
                changed = True
        if changed:
            store["generated_at"] = _iso_now()
            _save_user_profile(store)


def ingest_mms_event(event: dict) -> None:
    """
    Public entrypoint. Call this from mms_events.py emit_event() to
    asynchronously ingest preference-relevant signals.
    """
    t = threading.Thread(target=_append_signal, args=(event,), daemon=True)
    t.start()
