#!/usr/bin/env python3
# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0
"""One-command aimem -> 65532:0 upgrade helper (Audit Lock #4).

Migrates an existing v1.0.4 `aimem` data directory to numeric non-root
`65532:0` ownership with OpenShift-compatible `2770` setgid directories and
`0660` files (`umask 0007`), and relocates legacy embedder cache off `$HOME`
into `<data-dir>/cache`. Refuses `/tmp`, `/var/tmp`, `/dev/shm`, or `tmpfs`.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

TARGET_UID: int = 65532
TARGET_GID: int = 0
DIR_MODE: int = 0o2770
FILE_MODE: int = 0o660
FORBIDDEN_TMP_PREFIXES: tuple[str, ...] = (
    "/tmp",
    "/var/tmp",
    "/private/tmp",
    "/dev/shm",
    "/run",
)


@dataclass
class MigrationReport:
    target_dir: Path
    dirs_updated: int = 0
    files_updated: int = 0
    cache_items_moved: int = 0
    chown_applied: bool = False
    dry_run: bool = False


def assert_disk_backed_path(path: Path) -> None:
    """Fail closed if path is inside /tmp, /var/tmp, /dev/shm, or /run."""
    resolved = str(path.resolve())
    for prefix in FORBIDDEN_TMP_PREFIXES:
        if resolved == prefix or resolved.startswith(prefix + "/"):
            raise ValueError(
                f"Refusing tmp/tmpfs target '{resolved}' (forbidden prefix '{prefix}')."
            )


def migrate_data_dir(
    data_dir: Path,
    legacy_cache_dir: Path | None = None,
    uid: int = TARGET_UID,
    gid: int = TARGET_GID,
    dry_run: bool = False,
    skip_chown: bool = False,
) -> MigrationReport:
    """Migrate directory permissions and ownership from aimem to 65532:0 (2770)."""
    assert_disk_backed_path(data_dir)
    if not data_dir.exists() or not data_dir.is_dir():
        raise FileNotFoundError(f"Data directory does not exist: {data_dir}")

    report = MigrationReport(target_dir=data_dir.resolve(), dry_run=dry_run)
    can_chown = (not skip_chown) and (os.geteuid() == 0)

    required_subdirs = (data_dir / "cache", data_dir / "home", data_dir / "scratch")
    for subdir in required_subdirs:
        if not subdir.exists() and not dry_run:
            subdir.mkdir(parents=True, exist_ok=True)

    if legacy_cache_dir is not None and legacy_cache_dir.exists():
        assert_disk_backed_path(legacy_cache_dir)
        dest_cache = data_dir / "cache"
        for item in sorted(legacy_cache_dir.iterdir()):
            dest_item = dest_cache / item.name
            if not dest_item.exists():
                if not dry_run:
                    shutil.move(str(item), str(dest_item))
                report.cache_items_moved += 1

    for root, dirnames, filenames in os.walk(data_dir):
        root_path = Path(root)
        if not dry_run:
            os.chmod(root_path, DIR_MODE)
            if can_chown:
                os.chown(root_path, uid, gid)
                report.chown_applied = True
        report.dirs_updated += 1

        for dirname in dirnames:
            dpath = root_path / dirname
            if dpath.is_symlink():
                continue
            if not dry_run:
                os.chmod(dpath, DIR_MODE)
                if can_chown:
                    os.chown(dpath, uid, gid)
                    report.chown_applied = True
            report.dirs_updated += 1

        for filename in filenames:
            fpath = root_path / filename
            if fpath.is_symlink():
                continue
            if not dry_run:
                os.chmod(fpath, FILE_MODE)
                if can_chown:
                    os.chown(fpath, uid, gid)
                    report.chown_applied = True
            report.files_updated += 1

    return report


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Migrate ai-memory data volume from aimem to numeric 65532:0 (2770 setgid)."
    )
    parser.add_argument("data_dir", type=Path, help="Persistent disk-backed ai-memory /data path.")
    parser.add_argument(
        "--legacy-cache-dir",
        type=Path,
        default=None,
        help="Optional legacy $HOME/.cache/ai-memory directory to move into <data_dir>/cache.",
    )
    parser.add_argument("--uid", type=int, default=TARGET_UID, help="Target UID (default: 65532).")
    parser.add_argument("--gid", type=int, default=TARGET_GID, help="Target GID (default: 0).")
    parser.add_argument("--dry-run", action="store_true", help="Report planned changes without writing.")
    parser.add_argument(
        "--skip-chown",
        action="store_true",
        help="Update 2770/0660 modes only without invoking chown (useful for rootless Podman tests).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        report = migrate_data_dir(
            data_dir=args.data_dir,
            legacy_cache_dir=args.legacy_cache_dir,
            uid=args.uid,
            gid=args.gid,
            dry_run=args.dry_run,
            skip_chown=args.skip_chown,
        )
    except Exception as exc:
        print(f"ERROR: migration failed: {exc}", file=sys.stderr)
        return 1

    mode_label = "DRY-RUN" if report.dry_run else "APPLIED"
    print(f"[{mode_label}] aimem -> {args.uid}:{args.gid} (2770/0660) on {report.target_dir}")
    print(f"  Directories processed : {report.dirs_updated}")
    print(f"  Files processed       : {report.files_updated}")
    print(f"  Cache items relocated : {report.cache_items_moved}")
    print(f"  chown applied         : {report.chown_applied}")
    if not report.chown_applied and not report.dry_run and not args.skip_chown:
        print("  NOTE: Run with sudo/root (or podman unshare) to apply numeric 65532:0 chown.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
