"""CLI entry point using click."""

from __future__ import annotations

import sys
from pathlib import Path

import click

from . import __version__


@click.group(invoke_without_command=True)
@click.option("--watch", is_flag=True, help="Watch mode: monitor for .pb changes and auto-export.")
@click.option("--project", type=click.Path(exists=True), help="Export only conversations for this project path.")
@click.option("--level", type=click.Choice(["basic", "thinking", "full"]), default="full", help="Export detail level.")
@click.option("--force", is_flag=True, help="Re-export all conversations ignoring .index.json.")
@click.option("--id", "conv_id", help="Export a specific conversation by cascade ID.")
@click.option("--today", is_flag=True, help="Export only today's conversations.")
@click.option("--all", "export_all", is_flag=True, help="Export all conversations without date filter.")
@click.option("--dry-run", is_flag=True, help="Show routing results without writing files.")
@click.option("--debounce", type=int, default=3, help="Debounce seconds for watch mode (default: 3).")
@click.version_option(__version__, prog_name="ag-conv-exporter")
@click.pass_context
def main(ctx, watch, project, level, force, conv_id, today, export_all, dry_run, debounce):
    """Auto-route and export Antigravity conversations per-project as Markdown."""
    if ctx.invoked_subcommand is not None:
        return

    # Map level names to antigravity-history FieldLevel values
    level_map = {"basic": "default", "thinking": "thinking", "full": "full"}
    field_level = level_map[level]

    project_path = Path(project) if project else None

    if watch:
        _run_watch(
            project_path=project_path,
            field_level=field_level,
            debounce_seconds=debounce,
        )
    else:
        _run_export(
            project_path=project_path,
            field_level=field_level,
            force=force,
            conv_id=conv_id,
            today_only=today,
            export_all=export_all,
            dry_run=dry_run,
        )


@main.command()
def status():
    """Show LanguageServer connection status and routing table."""
    from .router import RoutingTable
    from .utils import log

    rt = RoutingTable()
    try:
        rt.build_from_api()
        click.echo(f"AG Conv Exporter v{__version__}\n")
        click.echo("LanguageServer: [OK] Connected\n")

        # Group by workspace
        workspace_counts: dict[str, int] = {}
        unrouted = 0
        for cid, path in rt.table.items():
            if path:
                key = str(path)
                workspace_counts[key] = workspace_counts.get(key, 0) + 1
            else:
                unrouted += 1

        total_convs = len(rt.table)
        total_ws = len(workspace_counts)

        click.echo(f"Routing Table ({total_ws} workspaces, {total_convs} conversations):")
        for ws_path, count in sorted(workspace_counts.items()):
            click.echo(f"  {ws_path}  ->  {count} conversations")
        if unrouted > 0:
            click.echo(f"  [!] (unrouted)  ->  {unrouted} conversations")

        # Show unrouted details
        unrouted_ids = [cid for cid, path in rt.table.items() if not path]
        if unrouted_ids:
            click.echo(f"\nUnrouted conversations (no workspace found):")
            for cid in unrouted_ids:
                title = rt.get_title(cid) or "Unknown"
                click.echo(f'  [!] {cid[:8]}  "{title}"')

    except Exception as e:
        click.echo(f"AG Conv Exporter v{__version__}\n")
        click.echo(f"LanguageServer: [ERR] Not connected ({e})")
        click.echo("\nMake sure Antigravity IDE is running with a workspace open.")
        sys.exit(1)


def _run_export(
    *,
    project_path: Path | None,
    field_level: str,
    force: bool,
    conv_id: str | None,
    today_only: bool,
    export_all: bool,
    dry_run: bool,
):
    """Run one-shot export."""
    from .exporter import run_export

    try:
        run_export(
            project_path=project_path,
            field_level=field_level,
            force=force,
            conv_id=conv_id,
            today_only=today_only,
            export_all=export_all,
            dry_run=dry_run,
        )
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


def _run_watch(
    *,
    project_path: Path | None,
    field_level: str,
    debounce_seconds: int,
):
    """Run watch mode."""
    from .watcher import run_watch

    try:
        run_watch(
            project_path=project_path,
            field_level=field_level,
            debounce_seconds=debounce_seconds,
        )
    except KeyboardInterrupt:
        click.echo("\nWatch mode stopped.")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)
