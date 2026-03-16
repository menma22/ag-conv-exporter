"""Core export orchestrator: routes conversations to projects and generates output."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .artifacts import extract_artifacts, save_artifacts
from .brain import copy_brain
from .formatter import generate_conversation_md, generate_metadata_json, _format_time
from .index import load_index, save_index, should_export, update_index_entry
from .router import RoutingTable
from .utils import log, make_folder_name
from .workspace import ensure_output_structure


@dataclass
class ExportResult:
    cascade_id: str
    title: str
    workspace_path: Path | None
    status: str  # "exported" | "updated" | "skipped" | "unrouted" | "failed"
    error: str | None = None


def run_export(
    *,
    project_path: Path | None = None,
    field_level: str = "full",
    force: bool = False,
    conv_id: str | None = None,
    today_only: bool = False,
    export_all: bool = False,
    dry_run: bool = False,
) -> list[ExportResult]:
    """Run a one-shot export of all (or filtered) conversations."""
    from antigravity_history.parser import parse_steps

    rt = RoutingTable()
    rt.build_from_api()

    # Determine which conversations to export
    conv_ids = rt.get_all_ids()

    if conv_id:
        conv_ids = [cid for cid in conv_ids if cid == conv_id or cid.startswith(conv_id)]
        if not conv_ids:
            log(f"[!] Conversation '{conv_id}' not found")
            return []

    if today_only:
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        conv_ids = [
            cid for cid in conv_ids
            if rt.get_summary(cid).get("createdTime", "").startswith(today_str)
            or rt.get_summary(cid).get("lastModifiedTime", "").startswith(today_str)
        ]

    if project_path:
        conv_ids = [
            cid for cid in conv_ids
            if rt.lookup(cid) and rt.lookup(cid).resolve() == project_path.resolve()
        ]

    results: list[ExportResult] = []
    exported_count = 0
    unrouted_list: list[tuple[str, str]] = []
    workspace_set: set[str] = set()

    for cid in conv_ids:
        ws_path = rt.lookup(cid)
        title = rt.get_title(cid) or "Untitled"
        summary = rt.get_summary(cid)

        if not ws_path:
            unrouted_list.append((cid, title))
            results.append(ExportResult(cid, title, None, "unrouted"))
            continue

        if dry_run:
            workspace_set.add(str(ws_path))
            results.append(ExportResult(cid, title, ws_path, "exported"))
            continue

        result = export_one(
            cascade_id=cid,
            title=title,
            summary=summary,
            workspace_path=ws_path,
            routing_table=rt,
            field_level=field_level,
            force=force,
        )
        results.append(result)
        if result.status in ("exported", "updated"):
            exported_count += 1
            workspace_set.add(str(ws_path))

    # Print summary
    if dry_run:
        _print_dry_run(results, unrouted_list)
    else:
        if exported_count > 0:
            log(f"Exported {exported_count} conversations across {len(workspace_set)} projects.")
        else:
            log("No new conversations to export.")

    if unrouted_list:
        log(f"[!] {len(unrouted_list)} conversations could not be routed to any workspace:")
        for cid, title in unrouted_list:
            log(f'  [!] {cid[:8]}  "{title}"')

    return results


def export_one(
    *,
    cascade_id: str,
    title: str,
    summary: dict,
    workspace_path: Path,
    routing_table: RoutingTable,
    field_level: str = "full",
    force: bool = False,
) -> ExportResult:
    """Export a single conversation to its project folder."""
    from antigravity_history.api import get_trajectory_steps
    from antigravity_history.parser import parse_steps

    try:
        ag_data = ensure_output_structure(workspace_path)
        conv_dir = ag_data / "conversations"
        brain_dir = ag_data / "brain"

        # Check index for incremental update
        index_path = conv_dir / ".index.json"
        index_data = load_index(index_path)
        updated_at = summary.get("lastModifiedTime", "")

        if not force and not should_export(index_data, cascade_id, updated_at):
            return ExportResult(cascade_id, title, workspace_path, "skipped")

        # Get conversation steps from API
        endpoint = routing_table.get_endpoint(cascade_id)
        if not endpoint:
            return ExportResult(cascade_id, title, workspace_path, "failed", "No endpoint found")

        step_count = summary.get("stepCount", 100)
        if isinstance(step_count, str):
            step_count = int(step_count)

        steps = get_trajectory_steps(
            endpoint["port"],
            endpoint["csrf"],
            cascade_id,
            step_count,
        )

        if not steps:
            return ExportResult(cascade_id, title, workspace_path, "failed", "No steps returned")

        # Parse steps
        messages = parse_steps(steps, field_level)

        # Create output folder
        created_time = summary.get("createdTime", "")
        folder_name = make_folder_name(title, created_time, cascade_id)
        output_dir = conv_dir / folder_name
        output_dir.mkdir(parents=True, exist_ok=True)

        # Generate conversation.md
        md_content = generate_conversation_md(
            title=title,
            cascade_id=cascade_id,
            metadata=summary,
            messages=messages,
            workspace_path=workspace_path,
        )
        (output_dir / "conversation.md").write_text(md_content, encoding="utf-8")

        # Extract and save artifacts
        artifacts = extract_artifacts(messages)
        artifacts_meta = save_artifacts(artifacts, output_dir / "artifacts")

        # Generate metadata.json
        meta_content = generate_metadata_json(
            cascade_id=cascade_id,
            title=title,
            metadata=summary,
            messages=messages,
            workspace_path=workspace_path,
            artifacts_list=artifacts_meta,
        )
        (output_dir / "metadata.json").write_text(
            json.dumps(meta_content, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # Copy brain data
        copy_brain(cascade_id, brain_dir)

        # Update index
        update_index_entry(index_data, cascade_id, title, updated_at, folder_name)
        index_data["workspace_path"] = str(workspace_path)
        save_index(index_path, index_data)

        ws_name = workspace_path.name
        log(f"{ws_name} ← {title} ({cascade_id[:8]})")

        return ExportResult(cascade_id, title, workspace_path, "exported")

    except Exception as e:
        log(f"[!] Failed to export {cascade_id[:8]}: {e}", error=True)
        return ExportResult(cascade_id, title, workspace_path, "failed", str(e))


def _print_dry_run(results: list[ExportResult], unrouted: list[tuple[str, str]]) -> None:
    """Print dry-run routing preview."""
    from collections import defaultdict

    by_workspace: dict[str, list[ExportResult]] = defaultdict(list)

    for r in results:
        if r.workspace_path:
            by_workspace[str(r.workspace_path)].append(r)

    print("[DRY RUN] Routing results:\n")

    for ws_path, convs in sorted(by_workspace.items()):
        print(f"  {ws_path}\\antigravity-data\\")
        print(f"    conversations/")
        for r in convs:
            folder = make_folder_name(r.title, "", r.cascade_id)
            print(f"      └── {folder}")
        print(f"    brain/")
        for r in convs:
            print(f"      └── {r.cascade_id[:8]}../")
        print()

    if unrouted:
        print(f"  Skipped ([!] unrouted -- no workspace found):")
        for cid, title in unrouted:
            print(f'    [!] {cid[:8]}  "{title}"')
        print()

    routed_count = sum(len(v) for v in by_workspace.values())
    ws_count = len(by_workspace)
    print(f"Total: {routed_count} conversations to export across {ws_count} projects, {len(unrouted)} unrouted")
