"""Routing table: maps conversation IDs to workspace paths via LanguageServer API."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from .utils import get_cache_path, log, uri_to_path


class RoutingTable:
    """Maps cascade_id → workspace_path using the LanguageServer API."""

    def __init__(self):
        self._table: dict[str, Path | None] = {}
        self._titles: dict[str, str] = {}
        self._summaries: dict[str, dict] = {}
        self._cascade_to_endpoint: dict[str, dict] = {}
        self._endpoints: list[dict] = []

    @property
    def table(self) -> dict[str, Path | None]:
        return self._table

    @property
    def endpoints(self) -> list[dict]:
        return self._endpoints

    def build_from_api(self) -> None:
        """Build routing table from LanguageServer API (Antigravity must be running)."""
        from antigravity_history.discovery import discover_language_servers, find_all_endpoints
        from antigravity_history.api import get_all_trajectories_merged

        servers = discover_language_servers()
        if not servers:
            raise ConnectionError("No Antigravity LanguageServer found. Is Antigravity running?")

        endpoints = find_all_endpoints(servers)
        if not endpoints:
            raise ConnectionError("No working LanguageServer endpoints found.")

        self._endpoints = endpoints
        summaries, cascade_ep, failed = get_all_trajectories_merged(endpoints)

        self._cascade_to_endpoint = cascade_ep
        self._summaries = summaries

        for cid, info in summaries.items():
            # Extract title
            title = info.get("title", "")
            self._titles[cid] = title

            # Extract workspace path
            workspaces = info.get("workspaces", [])
            if not workspaces:
                traj_meta = info.get("trajectoryMetadata", {})
                if isinstance(traj_meta, dict):
                    workspaces = traj_meta.get("workspaces", [])

            ws_path = None
            if workspaces and isinstance(workspaces, list):
                for ws in workspaces:
                    uri = ws.get("workspaceFolderAbsoluteUri", "")
                    if uri:
                        ws_path = uri_to_path(uri)
                        break

            self._table[cid] = ws_path

        self._save_cache()

        if failed:
            for port, err in failed:
                log(f"[!] Endpoint port {port} failed: {err}", error=True)

    def build_from_cache(self) -> bool:
        """Load routing table from persistent cache. Returns True if cache loaded."""
        cache_path = get_cache_path()
        if not cache_path.exists():
            return False
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            for cid, entry in data.items():
                path_str = entry.get("path")
                self._table[cid] = Path(path_str) if path_str else None
                self._titles[cid] = entry.get("title", "")
            return True
        except (json.JSONDecodeError, OSError):
            return False

    def lookup(self, cascade_id: str) -> Path | None:
        """Look up workspace path for a conversation."""
        return self._table.get(cascade_id)

    def get_title(self, cascade_id: str) -> str | None:
        """Get conversation title."""
        return self._titles.get(cascade_id)

    def get_summary(self, cascade_id: str) -> dict:
        """Get full summary dict for a conversation."""
        return self._summaries.get(cascade_id, {})

    def get_endpoint(self, cascade_id: str) -> dict | None:
        """Get the LS endpoint for a conversation."""
        return self._cascade_to_endpoint.get(cascade_id)

    def get_all_ids(self) -> list[str]:
        """Get all conversation IDs."""
        return list(self._table.keys())

    def _save_cache(self) -> None:
        """Persist routing table to cache file."""
        cache_path = get_cache_path()
        data = {}
        for cid, path in self._table.items():
            data[cid] = {
                "path": str(path) if path else None,
                "title": self._titles.get(cid, ""),
            }
        try:
            cache_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass


class RoutingTableManager:
    """Wraps RoutingTable with periodic refresh for watch mode."""

    def __init__(self, refresh_interval: int = 60):
        self._rt = RoutingTable()
        self._refresh_interval = refresh_interval
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()

    @property
    def routing_table(self) -> RoutingTable:
        return self._rt

    def start(self) -> None:
        """Build initial routing table and start periodic refresh."""
        self._rt.build_from_api()
        self._schedule_refresh()

    def lookup(self, cascade_id: str) -> Path | None:
        with self._lock:
            return self._rt.lookup(cascade_id)

    def force_refresh_for(self, cascade_id: str) -> Path | None:
        """Force rebuild routing table and look up a specific ID."""
        with self._lock:
            try:
                self._rt.build_from_api()
            except ConnectionError:
                pass
            return self._rt.lookup(cascade_id)

    def refresh(self) -> None:
        """Periodic refresh of the routing table."""
        with self._lock:
            try:
                old_keys = set(self._rt.table.keys())
                self._rt.build_from_api()
                new_keys = set(self._rt.table.keys())
                added = new_keys - old_keys
                if added:
                    log(f"Routing table updated: {len(added)} new conversations detected")
            except ConnectionError:
                log("[!] LanguageServer not available during refresh", error=True)
        self._schedule_refresh()

    def _schedule_refresh(self) -> None:
        self._timer = threading.Timer(self._refresh_interval, self.refresh)
        self._timer.daemon = True
        self._timer.start()

    def stop(self) -> None:
        if self._timer:
            self._timer.cancel()
            self._timer = None
