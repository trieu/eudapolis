import json
import os
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = b"PGDMP test archive"
SCHEMA = b"-- PostgreSQL schema\nCREATE TABLE test_table (id integer);\n"


def make_database_ops_project(tmp_path):
    project = tmp_path / "project with spaces"
    project.mkdir()
    shutil.copy2(ROOT / "database_ops.sh", project / "database_ops.sh")
    (project / ".env").write_text(
        "DATABASE_URL=postgresql+psycopg://test_user:test_password@127.0.0.1:5601/test_db\n",
        encoding="utf-8",
    )
    (project / "compose-dev.yaml").write_text("services: {}\n", encoding="utf-8")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker = bin_dir / "docker"
    docker.write_text(
        """#!/usr/bin/env python3
import json
import os
import sys

args = sys.argv[1:]
with open(os.environ["FAKE_DOCKER_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\\n")

if args == ["compose", "version"]:
    raise SystemExit(0)
if args[-4:] == ["up", "-d", "--wait", "postgres"]:
    raise SystemExit(0)

command = " ".join(args)
if "pg_dump" in command:
    if "--schema-only" in command:
        sys.stdout.buffer.write(b"-- PostgreSQL schema\\nCREATE TABLE test_table (id integer);\\n")
    else:
        sys.stdout.buffer.write(b"PGDMP test archive")
    raise SystemExit(0)
if "pg_restore" in command:
    archive = sys.stdin.buffer.read()
    if "--list" in args:
        raise SystemExit(0 if archive.startswith(b"PGDMP") else 1)
    with open(os.environ["FAKE_RESTORE_CAPTURE"], "wb") as output:
        output.write(archive)
    raise SystemExit(1 if os.environ.get("FAKE_RESTORE_FAIL") == "1" else 0)

print("Unexpected Docker arguments", file=sys.stderr)
raise SystemExit(2)
""",
        encoding="utf-8",
    )
    docker.chmod(0o755)
    return project, bin_dir, tmp_path / "docker-calls.jsonl"


def run_database_ops(project, bin_dir, log, mode, *, input_text=None, extra_env=None):
    environment = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.defpath}",
        "FAKE_DOCKER_LOG": str(log),
        "FAKE_RESTORE_CAPTURE": str(log.parent / "restored-archive.dump"),
        "FAKE_RESTORE_FAIL": "0",
        **(extra_env or {}),
    }
    return subprocess.run(
        [str(project / "database_ops.sh"), mode],
        cwd=Path(__file__).resolve().parents[1],
        env=environment,
        input=input_text,
        capture_output=True,
        text=True,
        check=False,
    )


def docker_calls(log):
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def test_backup_creates_private_custom_format_dump(tmp_path):
    project, bin_dir, log = make_database_ops_project(tmp_path)

    result = run_database_ops(project, bin_dir, log, "--backup")

    assert result.returncode == 0, result.stderr
    backups = list((project / "backups").glob("eudapolis-*.dump"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == ARCHIVE
    assert backups[0].stat().st_mode & 0o777 == 0o600

    calls = docker_calls(log)
    assert calls[0] == ["compose", "version"]
    assert calls[1][-4:] == ["up", "-d", "--wait", "postgres"]
    assert any("pg_dump" in argument and "--format=custom" in argument for argument in calls[2])
    assert any("pg_restore" in argument for argument in calls[3])


def test_export_schema_creates_plain_sql_dump(tmp_path):
    project, bin_dir, log = make_database_ops_project(tmp_path)

    result = run_database_ops(project, bin_dir, log, "--export-schema")

    assert result.returncode == 0, result.stderr
    schema_files = list((project / "backups").glob("eudapolis-schema-*.sql"))
    assert len(schema_files) == 1
    assert schema_files[0].read_bytes() == SCHEMA
    assert schema_files[0].stat().st_mode & 0o777 == 0o600
    calls = docker_calls(log)
    assert any("pg_dump" in argument and "--schema-only" in argument for argument in calls[2])


def test_restore_uses_newest_backup_and_requires_confirmation(tmp_path):
    project, bin_dir, log = make_database_ops_project(tmp_path)
    backup_dir = project / "backups"
    backup_dir.mkdir()
    older = backup_dir / "eudapolis-older.dump"
    newest = backup_dir / "eudapolis-newest.dump"
    older.write_bytes(b"PGDMP older archive")
    newest.write_bytes(b"PGDMP newest archive")
    os.utime(older, (100, 100))
    os.utime(newest, (200, 200))

    result = run_database_ops(project, bin_dir, log, "--restore", input_text="RESTORE\n")

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "restored-archive.dump").read_bytes() == b"PGDMP newest archive"
    assert str(newest) in result.stderr
    calls = docker_calls(log)
    assert calls[1][-4:] == ["up", "-d", "--wait", "postgres"]
    assert "pg_restore" in calls[2]
    assert "--list" in calls[2]
    restore_command = " ".join(calls[3])
    assert "--clean" in restore_command
    assert "--single-transaction" in restore_command


def test_restore_cancel_does_not_start_postgres_or_restore(tmp_path):
    project, bin_dir, log = make_database_ops_project(tmp_path)
    backup_dir = project / "backups"
    backup_dir.mkdir()
    (backup_dir / "eudapolis-backup.dump").write_bytes(ARCHIVE)

    result = run_database_ops(project, bin_dir, log, "--restore", input_text="no\n")

    assert result.returncode != 0
    assert "Restore cancelled." in result.stderr
    assert docker_calls(log) == [["compose", "version"]]
    assert not (tmp_path / "restored-archive.dump").exists()
