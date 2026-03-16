"""Watch mode: monitor .pb file changes and auto-export with debouncing."""

from __future__ import annotations

import signal
import threading
import time
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from .utils import get_conversations_dir, log


class DebouncedHandler(FileSystemEventHandler):
    """File system event handler with per-file debouncing."""

    def __init__(self, callback, debounce_seconds: int = 3):
        super().__init__()
        self.callback = callback
        self.debounce_seconds = debounce_seconds
        self._timers: dict[str, threading.Timer] = {}
        self._lock = threading.Lock()

    def on_modified(self, event):
        if event.is_directory:
            return
        if not event.src_path.endswith('.pb'):
            return
        self._debounce(event.src_path)

    def on_created(self, event):
        if event.is_directory:
            return
        if not event.src_path.endswith('.pb'):
            return
        self._debounce(event.src_path)

    def _debounce(self, pb_path: str):
        with self._lock:
            if pb_path in self._timers:
                self._timers[pb_path].cancel()

            timer = threading.Timer(
                self.debounce_seconds,
                self._fire,
                args=[pb_path],
            )
            timer.daemon = True
            self._timers[pb_path] = timer
            timer.start()

    def _fire(self, pb_path: str):
        with self._lock:
            self._timers.pop(pb_path, None)

        uuid = Path(pb_path).stem
        try:
            self.callback(uuid)
        except Exception as e:
            log(f"[!] Export callback failed for {uuid[:8]}: {e}", error=True)


def run_watch(
    *,
    project_path: Path | None = None,
    field_level: str = "full",
    debounce_seconds: int = 3,
) -> None:
    """Run the watch mode: monitor conversations/ and auto-export on changes."""
    from .router import RoutingTableManager
    from .exporter import export_one

    conv_dir = get_conversations_dir()
    if not conv_dir.exists():
        log(f"[!] Conversations directory not found: {conv_dir}", error=True)
        return

    # Initialize routing table manager
    log("Starting watch mode...")
    manager = RoutingTableManager(refresh_interval=60)

    # Try to connect, with retry loop
    connected = False
    while not connected:
        try:
            manager.start()
            connected = True
            rt = manager.routing_table
            conv_count = len(rt.get_all_ids())
            log(f"[OK] Connected. Tracking {conv_count} conversations.")
        except ConnectionError as e:
            log(f"[!] {e} Retrying in 30s...", error=True)
            time.sleep(30)

    # Set up graceful shutdown
    shutdown_event = threading.Event()

    def signal_handler(signum, frame):
        log("Shutting down...")
        shutdown_event.set()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    def on_change(cascade_id: str):
        """Called when a .pb file changes (after debounce)."""
        rt = manager.routing_table

        # Look up workspace
        ws_path = manager.lookup(cascade_id)
        if ws_path is None:
            # Try force refresh (new conversation might not be in table yet)
            ws_path = manager.force_refresh_for(cascade_id)

        if ws_path is None:
            log(f"[!] UNROUTED: {cascade_id[:8]} -- no workspace found")
            return

        # Filter by --project if specified
        if project_path and ws_path.resolve() != project_path.resolve():
            return

        title = rt.get_title(cascade_id) or "Untitled"
        summary = rt.get_summary(cascade_id)

        # Re-fetch summary if empty (new conversation)
        if not summary:
            manager.force_refresh_for(cascade_id)
            summary = rt.get_summary(cascade_id)

        try:
            result = export_one(
                cascade_id=cascade_id,
                title=title,
                summary=summary if summary else {"stepCount": 100},
                workspace_path=ws_path,
                routing_table=rt,
                field_level=field_level,
                force=True,  # Always re-export in watch mode
            )
            if result.status == "failed":
                # Check if it's a connection error
                if result.error and "connect" in result.error.lower():
                    _handle_reconnect(manager, cascade_id, on_change)
        except Exception as e:
            if "connect" in str(e).lower() or "timeout" in str(e).lower():
                _handle_reconnect(manager, cascade_id, on_change)
            else:
                log(f"[!] Export failed for {cascade_id[:8]}: {e}", error=True)

    # Start file watcher
    handler = DebouncedHandler(on_change, debounce_seconds)
    observer = Observer()
    observer.schedule(handler, str(conv_dir), recursive=False)
    observer.start()

    log(f"Watching {conv_dir}")
    log(f"   Debounce: {debounce_seconds}s | Routing refresh: 60s")
    if project_path:
        log(f"   Filter: {project_path}")
    log("   Press Ctrl+C to stop.\n")

    # Wait for shutdown
    try:
        shutdown_event.wait()
    except KeyboardInterrupt:
        pass
    finally:
        observer.stop()
        observer.join()
        manager.stop()
        log("Watch mode stopped.")


def _handle_reconnect(manager, cascade_id: str, callback):
    """Handle LanguageServer disconnection with retry loop."""
    log("[!] LanguageServer not available. Waiting for reconnect...")

    while True:
        time.sleep(30)
        try:
            manager.routing_table.build_from_api()
            log("[OK] Reconnected to LanguageServer.")
            # Retry the failed export
            callback(cascade_id)
            return
        except ConnectionError:
            log("[!] Still waiting for LanguageServer...", error=True)
