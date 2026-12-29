#!/usr/bin/env python3
# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0
"""60-second zero-to-proof bootstrap for compose/singleton-cluster.

Creates disk-backed 0700/2770 directories (zero /tmp or tmpfs), mints a local
operator CA isolated in ./operator-ca/ (0700, NEVER mounted into runtime
containers), signs RO leaf TLS certificates into ./runtime-certs/, writes a
0600 .env with a >=32-char cryptographic AI_MEMORY_API_KEY, and prints a
copy-paste MCP client configuration without leaking secret values to stdout.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

FORBIDDEN_TMP_PREFIXES: tuple[str, ...] = (
    "/tmp",
    "/var/tmp",
    "/private/tmp",
    "/dev/shm",
    "/run",
)
MIN_API_KEY_LENGTH: int = 32
API_KEY_TOKEN_BYTES: int = 36
DEFAULT_CERT_DAYS: int = 365
DEFAULT_CA_DAYS: int = 1825
DEFAULT_HOSTNAME: str = "localhost"
DEFAULT_PORT: int = 9077


def assert_not_tmpfs_path(path: Path) -> None:
    """Fail closed if target path resides under any forbidden /tmp or tmpfs prefix."""
    resolved = path.resolve()
    resolved_str = str(resolved)
    for prefix in FORBIDDEN_TMP_PREFIXES:
        if resolved_str == prefix or resolved_str.startswith(prefix + "/"):
            raise ValueError(
                f"Refusing tmp/tmpfs path '{resolved_str}' (forbidden prefix '{prefix}'). "
                "Use a persistent disk-backed directory."
            )


def run_openssl(args: list[str], cwd: Path) -> None:
    """Run openssl with argument list (never shell=True) and fail closed on error."""
    result = subprocess.run(
        ["openssl", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"openssl {' '.join(args[:2])} failed (rc={result.returncode}): {result.stderr.strip()}"
        )


def generate_tls_bundle(
    operator_ca_dir: Path,
    runtime_certs_dir: Path,
    work_dir: Path,
    hostname: str,
    force: bool,
) -> None:
    """Mint isolated operator CA (0700) and RO runtime leaf cert/key bundle."""
    ca_key = operator_ca_dir / "ca.key"
    ca_crt = operator_ca_dir / "ca.crt"
    server_key = runtime_certs_dir / "server.key"
    server_crt = runtime_certs_dir / "server.crt"
    runtime_ca_crt = runtime_certs_dir / "ca.crt"

    if server_crt.exists() and server_key.exists() and runtime_ca_crt.exists() and not force:
        return

    ext_file = work_dir / "server-ext.cnf"
    csr_file = work_dir / "server.csr"
    serial_file = work_dir / "ca.srl"
    ext_file.write_text(
        "\n".join(
            [
                "basicConstraints=CA:FALSE",
                "keyUsage=digitalSignature,keyEncipherment",
                "extendedKeyUsage=serverAuth",
                f"subjectAltName=DNS:{hostname},DNS:ai-memory,IP:127.0.0.1",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    if not ca_key.exists() or not ca_crt.exists() or force:
        run_openssl(
            [
                "req",
                "-x509",
                "-newkey",
                "ec",
                "-pkeyopt",
                "ec_paramgen_curve:prime256v1",
                "-nodes",
                "-days",
                str(DEFAULT_CA_DAYS),
                "-subj",
                "/CN=ai-memory-singleton-operator-ca/O=AlphaOne",
                "-keyout",
                str(ca_key),
                "-out",
                str(ca_crt),
            ],
            cwd=work_dir,
        )
        os.chmod(ca_key, 0o600)
        os.chmod(ca_crt, 0o644)

    run_openssl(
        [
            "req",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:prime256v1",
            "-nodes",
            "-subj",
            f"/CN={hostname}/O=AlphaOne",
            "-keyout",
            str(server_key),
            "-out",
            str(csr_file),
        ],
        cwd=work_dir,
    )
    run_openssl(
        [
            "x509",
            "-req",
            "-in",
            str(csr_file),
            "-CA",
            str(ca_crt),
            "-CAkey",
            str(ca_key),
            "-CAcreateserial",
            "-CAserial",
            str(serial_file),
            "-out",
            str(server_crt),
            "-days",
            str(DEFAULT_CERT_DAYS),
            "-extfile",
            str(ext_file),
        ],
        cwd=work_dir,
    )
    shutil.copy2(ca_crt, runtime_ca_crt)
    os.chmod(server_key, 0o640)
    os.chmod(server_crt, 0o644)
    os.chmod(runtime_ca_crt, 0o644)


def write_env_file(env_path: Path, template_path: Path, port: int, force: bool) -> tuple[bool, str]:
    """Create 0600 .env with generated >=32-char AI_MEMORY_API_KEY. Returns (created, api_key)."""
    if env_path.exists() and not force:
        existing_key = ""
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            if raw_line.startswith("AI_MEMORY_API_KEY="):
                existing_key = raw_line.split("=", 1)[1].strip().strip('"').strip("'")
                break
        return False, existing_key

    api_key = secrets.token_urlsafe(API_KEY_TOKEN_BYTES)
    if len(api_key) < MIN_API_KEY_LENGTH:
        raise RuntimeError("Generated API key failed minimum length invariant")

    if template_path.exists():
        lines = template_path.read_text(encoding="utf-8").splitlines()
    else:
        lines = [
            "AI_MEMORY_UID_GID=65532:0",
            "AI_MEMORY_PROFILE=full",
            "AI_MEMORY_BATMAN_MODE=enforcing",
            f"AI_MEMORY_HTTP_PORT={port}",
            "AI_MEMORY_API_KEY=",
        ]

    rendered: list[str] = []
    saw_key = False
    saw_port = False
    for line in lines:
        if line.startswith("AI_MEMORY_API_KEY="):
            rendered.append(f"AI_MEMORY_API_KEY={api_key}")
            saw_key = True
        elif line.startswith("AI_MEMORY_HTTP_PORT="):
            rendered.append(f"AI_MEMORY_HTTP_PORT={port}")
            saw_port = True
        else:
            rendered.append(line)
    if not saw_key:
        rendered.append(f"AI_MEMORY_API_KEY={api_key}")
    if not saw_port:
        rendered.append(f"AI_MEMORY_HTTP_PORT={port}")

    fd = os.open(str(env_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write("\n".join(rendered) + "\n")
    except Exception:
        raise
    os.chmod(env_path, 0o600)
    return True, api_key


def write_runtime_config(config_path: Path, api_key: str, force: bool) -> None:
    """Write top-level api_key in config.toml (required by ai-memory serve on 0.0.0.0)."""
    if not api_key:
        return
    if config_path.exists() and not force:
        return
    config_path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(config_path.parent.parent, 0o2770)
    os.chmod(config_path.parent, 0o2770)
    content = (
        "# Copyright 2026 AlphaOne LLC\n"
        "# SPDX-License-Identifier: Apache-2.0\n"
        "# Managed by compose/singleton-cluster/bootstrap.py\n"
        f'api_key = "{api_key}"\n'
        "\n"
        "[deployment]\n"
        'shape = "singleton"\n'
    )
    fd = os.open(str(config_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(content)
    os.chmod(config_path, 0o640)


def build_mcp_client_config(hostname: str, port: int, runtime_certs_dir: Path) -> dict[str, object]:
    """Build copy-paste MCP client config referencing secret env indirection (never raw secret)."""
    return {
        "mcpServers": {
            "ai-memory-singleton": {
                "transport": "https",
                "url": f"https://{hostname}:{port}/mcp",
                "headers": {
                    "Authorization": "Bearer ${AI_MEMORY_API_KEY}",
                },
                "tls": {
                    "caCertPath": str((runtime_certs_dir / "ca.crt").resolve()),
                },
            }
        }
    }


def bootstrap_stack(
    base_dir: Path,
    hostname: str = DEFAULT_HOSTNAME,
    port: int = DEFAULT_PORT,
    force: bool = False,
    skip_tls: bool = False,
) -> dict[str, object]:
    """Bootstrap directories, isolated CA, RO runtime certs, and 0600 .env."""
    assert_not_tmpfs_path(base_dir)
    base_dir = base_dir.resolve()
    base_dir.mkdir(parents=True, exist_ok=True)

    data_dir = base_dir / "data"
    cache_dir = data_dir / "cache"
    home_dir = data_dir / "home"
    scratch_dir = data_dir / "scratch"
    operator_ca_dir = base_dir / "operator-ca"
    runtime_certs_dir = base_dir / "runtime-certs"
    work_dir = base_dir / ".bootstrap-work"

    for directory, mode in (
        (data_dir, 0o2770),
        (cache_dir, 0o2770),
        (home_dir, 0o2770),
        (scratch_dir, 0o2770),
        (operator_ca_dir, 0o700),
        (runtime_certs_dir, 0o750),
        (work_dir, 0o700),
    ):
        directory.mkdir(parents=True, exist_ok=True)
        os.chmod(directory, mode)

    try:
        if not skip_tls:
            generate_tls_bundle(
                operator_ca_dir=operator_ca_dir,
                runtime_certs_dir=runtime_certs_dir,
                work_dir=work_dir,
                hostname=hostname,
                force=force,
            )
    finally:
        if work_dir.exists():
            shutil.rmtree(work_dir)

    env_path = base_dir / ".env"
    template_path = base_dir / ".env.example"
    env_created, api_key = write_env_file(env_path=env_path, template_path=template_path, port=port, force=force)
    config_path = home_dir / ".config" / "ai-memory" / "config.toml"
    write_runtime_config(config_path=config_path, api_key=api_key, force=force)

    # Align container ownership (65532:0 for /data, 0:0 for RO /keys/runtime) when run as root
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        for p in [data_dir, *data_dir.rglob("*")]:
            os.chown(p, 65532, 0)
        for p in [runtime_certs_dir, *runtime_certs_dir.rglob("*")]:
            os.chown(p, 0, 0)

    mcp_config = build_mcp_client_config(hostname=hostname, port=port, runtime_certs_dir=runtime_certs_dir)

    return {
        "base_dir": str(base_dir.resolve()),
        "data_dir": str(data_dir.resolve()),
        "operator_ca_dir": str(operator_ca_dir.resolve()),
        "runtime_certs_dir": str(runtime_certs_dir.resolve()),
        "env_path": str(env_path.resolve()),
        "env_created": env_created,
        "mcp_client_config": mcp_config,
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="60-second zero-to-proof bootstrap for ai-memory singleton-cluster."
    )
    parser.add_argument(
        "--dir",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="Target disk-backed directory (default: compose/singleton-cluster).",
    )
    parser.add_argument("--hostname", default=DEFAULT_HOSTNAME, help="TLS server SAN hostname.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Published HTTPS port.")
    parser.add_argument("--force", action="store_true", help="Regenerate certs and .env.")
    parser.add_argument(
        "--skip-tls",
        action="store_true",
        help="Skip openssl cert generation (for offline CI checks without openssl).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        summary = bootstrap_stack(
            base_dir=args.dir,
            hostname=args.hostname,
            port=args.port,
            force=args.force,
            skip_tls=args.skip_tls,
        )
    except Exception as exc:
        print(f"ERROR: bootstrap failed: {exc}", file=sys.stderr)
        return 1

    print("ai-memory singleton-cluster bootstrap complete (zero /tmp, CA isolated in 0700 dir).")
    print(f"  Data dir (2770)          : {summary['data_dir']}")
    print(f"  Operator CA (0700, host) : {summary['operator_ca_dir']}  [NEVER mounted in container]")
    print(f"  Runtime certs (RO mount) : {summary['runtime_certs_dir']}")
    print(f"  Env file (0600)          : {summary['env_path']}  [secret redacted from stdout]")
    print("\nStart stack:")
    print("  docker compose --env-file ../../digests/v1.0.5.env --env-file .env up -d")
    print("\nCopy-paste MCP client configuration (load AI_MEMORY_API_KEY from .env):")
    print(json.dumps(summary["mcp_client_config"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
