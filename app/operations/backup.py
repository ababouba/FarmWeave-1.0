"""Consistent SQLite backup, verification and guarded restore utilities.

Run restore only while the FarmWeave server is stopped. Backups are made using
SQLite's online backup API, then checked and accompanied by a SHA-256 manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import settings
from app.repositories.database import Database, SCHEMA_VERSION


class BackupError(RuntimeError):
    """Raised when a backup cannot be safely created, verified or restored."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _database_report(path: Path) -> dict[str, Any]:
    if not path.is_file() or path.stat().st_size == 0:
        raise BackupError("Database file does not exist or is empty.")
    try:
        connection = sqlite3.connect(f"file:{path.resolve().as_posix()}?mode=ro", uri=True, timeout=5)
        try:
            integrity = [row[0] for row in connection.execute("PRAGMA integrity_check").fetchall()]
            foreign_key_errors = [tuple(row) for row in connection.execute("PRAGMA foreign_key_check").fetchall()]
            schema_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
            }
        finally:
            connection.close()
    except sqlite3.DatabaseError as exc:
        raise BackupError(f"SQLite database could not be read: {exc.__class__.__name__}.") from exc

    required = {"assets", "observations", "missions", "commands", "audit_events"}
    missing = sorted(required - tables)
    if integrity != ["ok"]:
        raise BackupError("SQLite integrity_check did not return ok.")
    if foreign_key_errors:
        raise BackupError(f"SQLite foreign_key_check found {len(foreign_key_errors)} issue(s).")
    if schema_version < 1 or schema_version > SCHEMA_VERSION:
        raise BackupError(
            f"Database schema {schema_version} is outside the supported range 1..{SCHEMA_VERSION}."
        )
    if missing:
        raise BackupError("Database is missing required FarmWeave tables: " + ", ".join(missing))
    return {
        "integrity": "ok",
        "foreign_key_errors": 0,
        "schema_version": schema_version,
        "table_count": len(tables),
        "required_tables_present": True,
    }


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    data = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    with temporary.open("wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def create_backup(
    database_path: Path | str,
    backup_dir: Path | str,
    retention: int = 14,
) -> dict[str, Any]:
    source = Path(database_path).expanduser().resolve()
    destination_dir = Path(backup_dir).expanduser().resolve()
    if retention < 1 or retention > 365:
        raise BackupError("Retention must be between 1 and 365 backup files.")
    if not source.is_file():
        raise BackupError("The FarmWeave database does not exist. Start the application once before backing it up.")
    destination_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = destination_dir / f"farmweave-{stamp}.sqlite3"
    suffix = 1
    while target.exists():
        target = destination_dir / f"farmweave-{stamp}-{suffix}.sqlite3"
        suffix += 1
    temporary = target.with_suffix(target.suffix + ".tmp")
    try:
        source_conn = sqlite3.connect(str(source), timeout=8.0)
        destination_conn = sqlite3.connect(str(temporary), timeout=8.0)
        try:
            source_conn.backup(destination_conn, pages=256, sleep=0.05)
            destination_conn.commit()
        finally:
            destination_conn.close()
            source_conn.close()
        with temporary.open("rb+") as stream:
            os.fsync(stream.fileno())
        report = _database_report(temporary)
        digest = sha256_file(temporary)
        os.replace(temporary, target)
        manifest = {
            "format": "farmweave-sqlite-backup-v1",
            "created_at": utc_now(),
            "application_version": settings.APP_VERSION,
            "database_file": target.name,
            "size_bytes": target.stat().st_size,
            "sha256": digest,
            **report,
        }
        _atomic_write_json(target.with_suffix(target.suffix + ".manifest.json"), manifest)
        _apply_retention(destination_dir, retention)
        return {"path": str(target), "manifest": str(target.with_suffix(target.suffix + ".manifest.json")), **manifest}
    except (OSError, sqlite3.Error) as exc:
        temporary.unlink(missing_ok=True)
        target.unlink(missing_ok=True)
        target.with_suffix(target.suffix + ".manifest.json").unlink(missing_ok=True)
        raise BackupError(f"Backup creation failed: {exc.__class__.__name__}.") from exc


def _apply_retention(directory: Path, retention: int) -> None:
    backups = sorted(
        directory.glob("farmweave-*.sqlite3"),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )
    for obsolete in backups[retention:]:
        obsolete.unlink(missing_ok=True)
        obsolete.with_suffix(obsolete.suffix + ".manifest.json").unlink(missing_ok=True)


def verify_backup(backup_path: Path | str) -> dict[str, Any]:
    backup = Path(backup_path).expanduser().resolve()
    manifest_path = backup.with_suffix(backup.suffix + ".manifest.json")
    if not backup.is_file() or not manifest_path.is_file():
        raise BackupError("Backup file or its SHA-256 manifest is missing.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BackupError("Backup manifest is unreadable.") from exc
    if not isinstance(manifest, dict) or manifest.get("format") != "farmweave-sqlite-backup-v1":
        raise BackupError("Backup manifest format is not supported.")
    if manifest.get("database_file") != backup.name:
        raise BackupError("Backup manifest does not match the selected file.")
    try:
        actual_digest = sha256_file(backup)
        expected_schema = int(manifest.get("schema_version", -1))
        expected_size = int(manifest.get("size_bytes", -1))
    except (OSError, TypeError, ValueError) as exc:
        raise BackupError("Backup manifest or file metadata is invalid.") from exc
    if actual_digest != manifest.get("sha256"):
        raise BackupError("SHA-256 verification failed. The backup may be damaged or modified.")
    report = _database_report(backup)
    if expected_schema != report["schema_version"]:
        raise BackupError("Database schema does not match its manifest.")
    if expected_size != backup.stat().st_size:
        raise BackupError("Backup size does not match its manifest.")
    return {"valid": True, "path": str(backup), "sha256": actual_digest, **report}


def restore_backup(
    backup_path: Path | str,
    database_path: Path | str,
    rollback_dir: Path | str,
) -> dict[str, Any]:
    """Restore verified backup atomically; preserve an existing DB as rollback copy."""
    verification = verify_backup(backup_path)
    backup = Path(backup_path).expanduser().resolve()
    target = Path(database_path).expanduser().resolve()
    rollback_directory = Path(rollback_dir).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    rollback_directory.mkdir(parents=True, exist_ok=True)

    rollback_result: dict[str, Any] | None = None
    if target.exists() and target.stat().st_size:
        rollback_result = create_backup(target, rollback_directory, retention=30)

    fd, temp_name = tempfile.mkstemp(prefix="farmweave-restore-", suffix=".sqlite3", dir=target.parent)
    os.close(fd)
    temporary = Path(temp_name)
    try:
        shutil.copyfile(backup, temporary)
        # Run supported migrations against the temporary file before replacing the live file.
        Database(temporary).migrate()
        # Migrations use WAL; checkpoint before the atomic file replacement so
        # schema changes are not left in a sidecar beside the temporary file.
        migrated_conn = sqlite3.connect(str(temporary), timeout=8.0)
        try:
            migrated_conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            migrated_conn.execute("PRAGMA journal_mode = DELETE")
        finally:
            migrated_conn.close()
        Path(str(temporary) + "-wal").unlink(missing_ok=True)
        Path(str(temporary) + "-shm").unlink(missing_ok=True)
        restored_report = _database_report(temporary)
        if restored_report["schema_version"] != SCHEMA_VERSION:
            raise BackupError("Restored database did not reach the current schema version.")
        # SQLite sidecar files must not survive a stopped-app replacement.
        Path(str(target) + "-wal").unlink(missing_ok=True)
        Path(str(target) + "-shm").unlink(missing_ok=True)
        Path(str(target) + "-journal").unlink(missing_ok=True)
        os.replace(temporary, target)
    except Exception as exc:
        temporary.unlink(missing_ok=True)
        if isinstance(exc, BackupError):
            raise
        raise BackupError(f"Restore failed before completion: {exc.__class__.__name__}.") from exc
    return {
        "restored": True,
        "database_path": str(target),
        "backup_sha256": verification["sha256"],
        "schema_version": restored_report["schema_version"],
        "rollback_backup": rollback_result,
        "note": "Restore is complete. Start FarmWeave and review /api/health before operational use.",
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="FarmWeave SQLite backup and recovery utility")
    parser.add_argument("--database", default=str(settings.DB_PATH), help="SQLite database path")
    parser.add_argument("--backup-dir", default=str(settings.DATA_DIR / "backups"), help="Backup directory")
    parser.add_argument("--retention", type=int, default=14, help="Number of backup files to retain")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("create", help="Create and verify a consistent SQLite backup")
    verify = sub.add_parser("verify", help="Verify a backup against its manifest and SQLite integrity checks")
    verify.add_argument("backup_path")
    restore = sub.add_parser("restore", help="Restore a verified backup (stop FarmWeave first)")
    restore.add_argument("backup_path")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "create":
            result = create_backup(args.database, args.backup_dir, args.retention)
        elif args.command == "verify":
            result = verify_backup(args.backup_path)
        else:
            result = restore_backup(args.backup_path, args.database, Path(args.backup_dir) / "rollback")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except BackupError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
