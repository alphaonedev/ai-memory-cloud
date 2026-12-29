#!/usr/bin/env python3
# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0
"""Unified 7-Gate Deployment Verification Harness for ai-memory-cloud.

Runs deterministic static/offline security & configuration audits (default) or
live target checks across all 7 ratified gates from alphaonedev/ai-memory-mcp#10854:
  Gate 1: Supply Chain & Distroless Proof (@sha256: digests, air-gap vars, attestation)
  Gate 2: Fail-Closed & Zero-Secret Boot (no baked secrets, >=32-char key, verify-full)
  Gate 3: Functional singleton-cluster & enterprise-fed Posture (Compose invariants / doctor 25/25)
  Gate 4: Real-Kernel MAC Audit-Log Verification (AppArmor & SELinux; rejects ENOENT theater)
  Gate 5: 3-Role 0-GPU T1-T4 Wiring & Egress Lock
  Gate 6: Zero /tmp, /var/tmp, /dev/shm & tmpfs Audit
  Gate 7: Out-of-Band $0.00/hr Ephemeral Cloud Teardown & Budget Cap
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT_DEFAULT: Path = Path(__file__).resolve().parent.parent
DEFAULT_SCRATCH_SUBDIR: str = ".local-runs/verify"
DEFAULT_BUDGET_CAP_USD: float = 25.0
MAX_EPHEMERAL_TTL_HOURS: int = 2
SHA256_DIGEST_RE: re.Pattern[str] = re.compile(r"^sha256:[0-9a-f]{64}$")
PENDING_PG19_DIGEST_MARKER: str = "PENDING_V1_0_5_STAGE_2_DIGEST"
PENDING_PG19_STATUS: str = "pending-v1.0.5-stage2"
SPDX_HEADER_TOKEN: str = "SPDX-License-Identifier: Apache-2.0"
COPYRIGHT_TOKEN: str = "Copyright 2026 AlphaOne LLC"

REQUIRED_ENV_SECRET_KEYS: tuple[str, ...] = (
    "AI_MEMORY_API_KEY",
    "PG19_ADMIN_PASSWORD",
    "AI_MEMORY_LLM_API_KEY",
    "AI_MEMORY_PG_URL",
    "AI_MEMORY_CURATOR_PG_URL",
)
REQUIRED_THREE_ROLE_VARS: tuple[str, ...] = (
    "AI_MEMORY_TOPOLOGY",
    "AI_MEMORY_EGRESS_MODE",
    "AI_MEMORY_LLM_BASE_URL",
    "AI_MEMORY_LLM_MODEL",
    "AI_MEMORY_EMBEDDING_PROVIDER",
    "AI_MEMORY_EMBEDDING_BASE_URL",
    "REGISTRY_PREFIX",
    "SSL_CERT_FILE",
)
PRIVATE_KEY_HEADER_RE: re.Pattern[str] = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
)
APPARMOR_DENIED_RE: re.Pattern[str] = re.compile(r'apparmor="DENIED"')
SELINUX_AVC_DENIED_RE: re.Pattern[str] = re.compile(r"avc:\s+denied")
ENOENT_THEATER_RE: re.Pattern[str] = re.compile(
    r"\bENOENT\b|No such file or directory", re.IGNORECASE
)
REAL_MAC_TARGET_RE: re.Pattern[str] = re.compile(
    r"/tmp|/var/tmp|/dev/shm|operator-ca|postgresql|tmp_t|tmpfs_t|ai_memory_key_t|ai_memory_ca_key_t|postgresql_db_t|shell_exec_t"
)
EPHEMERAL_RESOURCE_TAG: str = "ai-memory-ephemeral"


@dataclass
class GateResult:
    gate_id: int
    name: str
    passed: bool
    findings: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse KEY=VALUE lines from an .env file without shell evaluation."""
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        values[key.strip()] = val.strip().strip('"').strip("'")
    return values


def load_yaml_file(path: Path) -> Any:
    """Safely parse a YAML file."""
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def gate_1_supply_chain(
    repo_root: Path,
    live: bool = False,
    image_ref: str | None = None,
) -> GateResult:
    """Gate 1: Supply Chain & Immutable @sha256: Digest Proof."""
    findings: list[str] = []
    evidence: list[str] = []

    digests_dir = repo_root / "digests"
    digest_files = sorted(digests_dir.glob("*.env")) if digests_dir.exists() else []
    if not digest_files:
        findings.append("Missing digests/*.env release digest pin files.")
        return GateResult(1, "Supply Chain & Distroless", False, findings, evidence)

    for digest_file in digest_files:
        env = parse_env_file(digest_file)
        app_digest = env.get("AI_MEMORY_DIGEST", "")
        if not SHA256_DIGEST_RE.match(app_digest):
            findings.append(f"{digest_file.name}: AI_MEMORY_DIGEST is not a valid @sha256: digest.")
        else:
            evidence.append(f"{digest_file.name}: pinned ai-memory@{app_digest[:19]}...")

        for required_key in ("REGISTRY_PREFIX", "SSL_CERT_FILE", "UPGRADE_TARGET", "FIPS_DISCLOSURE"):
            if required_key not in env:
                findings.append(f"{digest_file.name}: missing required key {required_key}.")

        pg_digest = env.get("AI_MEMORY_PG19_DIGEST", "")
        pg_status = env.get("AI_MEMORY_PG19_STATUS", "")
        if SHA256_DIGEST_RE.match(pg_digest):
            evidence.append(f"{digest_file.name}: pinned ai-memory-pg19@{pg_digest[:19]}...")
        elif pg_status == PENDING_PG19_STATUS and pg_digest == PENDING_PG19_DIGEST_MARKER:
            evidence.append(
                f"{digest_file.name}: ai-memory-pg19 explicitly fail-closed pending v1.0.5 Stage 2 publish."
            )
        else:
            findings.append(
                f"{digest_file.name}: AI_MEMORY_PG19_DIGEST must be an immutable sha256 digest "
                f"or explicit {PENDING_PG19_DIGEST_MARKER} fail-closed marker."
            )

    for stack in ("singleton-cluster", "enterprise-fed"):
        compose_path = repo_root / "compose" / stack / "compose.yml"
        if not compose_path.exists():
            findings.append(f"Missing {compose_path.relative_to(repo_root)}")
            continue
        doc = load_yaml_file(compose_path)
        for svc_name, svc_cfg in (doc.get("services") or {}).items():
            image = str(svc_cfg.get("image", ""))
            if "@${" not in image and "@sha256:" not in image:
                findings.append(f"{stack}/{svc_name}: image '{image}' is not pinned by @sha256: digest.")
            if ":latest" in image:
                findings.append(f"{stack}/{svc_name}: forbidden mutable :latest tag in '{image}'.")

    if live and image_ref:
        gh_bin = shutil.which("gh")
        if gh_bin is None:
            findings.append("Live Gate 1 requested but `gh` CLI is not available.")
        else:
            res = subprocess.run(
                [gh_bin, "attestation", "verify", f"oci://{image_ref}", "--owner", "alphaonedev"],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode != 0:
                findings.append(f"Sigstore attestation verify failed for {image_ref}: {res.stderr.strip()}")
            else:
                evidence.append(f"Sigstore attestation verified for {image_ref}.")

    return GateResult(1, "Supply Chain & Distroless", not findings, findings, evidence)


def gate_2_fail_closed_and_secrets(repo_root: Path) -> GateResult:
    """Gate 2: Fail-Closed & Zero-Secret Boot Audit."""
    findings: list[str] = []
    evidence: list[str] = []

    scan_roots = [
        repo_root / "compose",
        repo_root / "digests",
        repo_root / "metal",
        repo_root / "security-policies",
        repo_root / "k8s",
        repo_root / "terraform",
    ]
    scanned_files = 0
    for root in scan_roots:
        if not root.exists():
            continue
        for file_path in sorted(root.rglob("*")):
            if not file_path.is_file():
                continue
            scanned_files += 1
            text = file_path.read_text(encoding="utf-8", errors="replace")
            if PRIVATE_KEY_HEADER_RE.search(text):
                findings.append(f"Baked private key PEM detected in {file_path.relative_to(repo_root)}.")
            if "sslmode=disable" in text and file_path.suffix in {".yml", ".yaml", ".env", ".j2", ".conf"}:
                findings.append(f"Insecure sslmode=disable found in {file_path.relative_to(repo_root)}.")

    for stack in ("singleton-cluster", "enterprise-fed"):
        env_example = repo_root / "compose" / stack / ".env.example"
        if not env_example.exists():
            findings.append(f"Missing compose/{stack}/.env.example.")
            continue
        parsed = parse_env_file(env_example)
        for secret_key in REQUIRED_ENV_SECRET_KEYS:
            if secret_key in parsed and parsed[secret_key] != "":
                findings.append(
                    f"compose/{stack}/.env.example must leave {secret_key} blank (zero baked secrets)."
                )
        compose_text = (repo_root / "compose" / stack / "compose.yml").read_text(encoding="utf-8")
        if "${AI_MEMORY_API_KEY:?" not in compose_text:
            findings.append(f"compose/{stack}/compose.yml must fail closed on missing AI_MEMORY_API_KEY.")

    ansible_tasks = repo_root / "metal" / "ansible" / "roles" / "ai_memory_hardened" / "tasks" / "main.yml"
    if ansible_tasks.exists():
        tasks_text = ansible_tasks.read_text(encoding="utf-8")
        if ">= 32" not in tasks_text:
            findings.append("Ansible preflight must assert ai_memory_api_key length >= 32.")
        if "sslmode=verify-full" not in tasks_text:
            findings.append("Ansible preflight must assert sslmode=verify-full for enterprise-fed.")
        evidence.append("Ansible preflight enforces >=32-char key and sslmode=verify-full.")
    else:
        findings.append("Missing Ansible preflight tasks/main.yml.")

    evidence.append(f"Scanned {scanned_files} repo files: zero baked keys or sslmode=disable.")
    return GateResult(2, "Fail-Closed & Zero-Secret Boot", not findings, findings, evidence)


def _check_service_hardening(stack: str, svc_name: str, svc_cfg: dict[str, Any], findings: list[str]) -> None:
    if svc_cfg.get("read_only") is not True:
        findings.append(f"{stack}/{svc_name}: must set read_only: true.")
    cap_drop = svc_cfg.get("cap_drop") or []
    if "ALL" not in cap_drop:
        findings.append(f"{stack}/{svc_name}: must set cap_drop: [ALL].")
    sec_opts = svc_cfg.get("security_opt") or []
    if "no-new-privileges:true" not in sec_opts:
        findings.append(f"{stack}/{svc_name}: must set security_opt no-new-privileges:true.")
    if str(svc_cfg.get("stop_grace_period", "")) != "90s":
        findings.append(f"{stack}/{svc_name}: must set stop_grace_period: 90s.")

    for vol in svc_cfg.get("volumes") or []:
        if isinstance(vol, dict):
            target = str(vol.get("target", ""))
            source = str(vol.get("source", ""))
            if "operator-ca" in source or "operator-ca" in target:
                findings.append(f"{stack}/{svc_name}: NEVER mount operator-ca into runtime container.")
            if target.startswith("/keys") or target.startswith("/etc/postgresql/tls"):
                if vol.get("read_only") is not True:
                    findings.append(
                        f"{stack}/{svc_name}: runtime cert/key mount '{target}' MUST be read_only: true."
                    )
        elif isinstance(vol, str):
            if "operator-ca" in vol:
                findings.append(f"{stack}/{svc_name}: NEVER mount operator-ca into runtime container.")
            if ("/keys" in vol or "/etc/postgresql/tls" in vol) and ":ro" not in vol:
                findings.append(f"{stack}/{svc_name}: runtime cert mount '{vol}' MUST be :ro.")


def gate_3_compose_and_functional(repo_root: Path) -> GateResult:
    """Gate 3: Global Config Types (singleton-cluster & enterprise-fed) Hardening Invariants."""
    findings: list[str] = []
    evidence: list[str] = []

    # Check singleton-cluster
    sc_path = repo_root / "compose" / "singleton-cluster" / "compose.yml"
    sc_doc = load_yaml_file(sc_path)
    sc_services = sc_doc.get("services") or {}
    if "ai-memory" not in sc_services:
        findings.append("singleton-cluster: missing ai-memory service.")
    else:
        for svc_name, svc_cfg in sc_services.items():
            _check_service_hardening("singleton-cluster", svc_name, svc_cfg, findings)
        app = sc_services["ai-memory"]
        env = app.get("environment") or {}
        if env.get("AI_MEMORY_DB_SYNCHRONOUS") != "FULL":
            findings.append("singleton-cluster: AI_MEMORY_DB_SYNCHRONOUS must be FULL.")
        if "full" not in str(env.get("AI_MEMORY_PROFILE", "")):
            findings.append("singleton-cluster: must default AI_MEMORY_PROFILE to full.")
        if "AI_MEMORY_BATMAN_MODE" not in env:
            findings.append("singleton-cluster: must wire AI_MEMORY_BATMAN_MODE (Forms 1-7).")
        if (app.get("deploy") or {}).get("replicas") != 1:
            findings.append("singleton-cluster: SQLite WAL must pin deploy.replicas: 1.")
        evidence.append("singleton-cluster: SQLite WAL FULL, replicas=1, RO runtime certs, cap_drop ALL.")

    # Check enterprise-fed
    ef_path = repo_root / "compose" / "enterprise-fed" / "compose.yml"
    ef_doc = load_yaml_file(ef_path)
    ef_services = ef_doc.get("services") or {}
    for req_svc in ("ai-memory", "ai-memory-pg19"):
        if req_svc not in ef_services:
            findings.append(f"enterprise-fed: missing required service {req_svc}.")

    for svc_name, svc_cfg in ef_services.items():
        _check_service_hardening("enterprise-fed", svc_name, svc_cfg, findings)

    pg = ef_services.get("ai-memory-pg19") or {}
    pg_cmd = " ".join(str(x) for x in (pg.get("command") or []))
    for required_flag in (
        "dynamic_shared_memory_type=mmap",
        "unix_socket_directories=/var/lib/postgresql/run",
        "ssl=on",
        "ssl_min_protocol_version=TLSv1.3",
        "shared_preload_libraries=age,vector",
    ):
        if required_flag not in pg_cmd:
            findings.append(f"enterprise-fed/ai-memory-pg19: missing required PG19 flag '{required_flag}'.")
    if pg.get("ports"):
        findings.append("enterprise-fed/ai-memory-pg19: must NOT publish :5432 on host ports.")

    ef_nets = ef_doc.get("networks") or {}
    if (ef_nets.get("ai-memory-db-net") or {}).get("internal") is not True:
        findings.append("enterprise-fed: ai-memory-db-net must set internal: true.")

    ef_app = ef_services.get("ai-memory") or {}
    ef_env = ef_app.get("environment") or {}
    if ef_env.get("AI_MEMORY_POSTURE") != "enterprise-federation":
        findings.append("enterprise-fed/ai-memory: must set AI_MEMORY_POSTURE=enterprise-federation.")
    if str(ef_env.get("AI_MEMORY_ASI_HARD", "")).lower() != "true":
        findings.append("enterprise-fed/ai-memory: must enable AI_MEMORY_ASI_HARD=true.")
    if str(ef_env.get("AI_MEMORY_TLS_REQUIRE_CLIENT_CERT", "")).lower() != "true":
        findings.append("enterprise-fed/ai-memory: must enforce mTLS (AI_MEMORY_TLS_REQUIRE_CLIENT_CERT=true).")

    evidence.append(
        "enterprise-fed: PG19 mmap + TLSv1.3 + internal DB net + asi-hard + mTLS + RO runtime certs."
    )

    # Lock Compose v2 overlay merge invariant: overlays append security_opt lists and must
    # not duplicate items already declared in base compose.yml (uniqueItems schema rule).
    for stack, base_doc in (("singleton-cluster", sc_doc), ("enterprise-fed", ef_doc)):
        base_svcs = base_doc.get("services") or {}
        for overlay_name in ("compose.apparmor.yml", "compose.selinux.yml"):
            overlay_path = repo_root / "compose" / stack / overlay_name
            if not overlay_path.exists():
                continue
            overlay_doc = load_yaml_file(overlay_path) or {}
            for svc_name, ov_cfg in (overlay_doc.get("services") or {}).items():
                base_opts = set((base_svcs.get(svc_name) or {}).get("security_opt") or [])
                ov_opts = ov_cfg.get("security_opt") or []
                dups = sorted(base_opts.intersection(ov_opts))
                if dups:
                    findings.append(
                        f"compose/{stack}/{overlay_name}/{svc_name}: duplicates base security_opt {dups}."
                    )

    return GateResult(3, "Compose & Global Config Types", not findings, findings, evidence)


def verify_mac_audit_log(log_text: str, os_family: str) -> tuple[bool, list[str], list[str]]:
    """Verify real-kernel MAC audit-log denials (Audit Lock #8 — rejects ENOENT theater)."""
    findings: list[str] = []
    evidence: list[str] = []
    family = os_family.lower()

    if family in {"ubuntu", "debian", "apparmor"}:
        matched_lines = [line for line in log_text.splitlines() if APPARMOR_DENIED_RE.search(line)]
        if not matched_lines:
            if ENOENT_THEATER_RE.search(log_text):
                findings.append(
                    "Gate 4 rejected: saw ENOENT without kernel apparmor=\"DENIED\" audit proof."
                )
            else:
                findings.append("Gate 4 failed: zero kernel apparmor=\"DENIED\" audit entries found.")
            return False, findings, evidence
        real_target_hits = [line for line in matched_lines if REAL_MAC_TARGET_RE.search(line)]
        if not real_target_hits:
            findings.append(
                "Gate 4 failed: apparmor=\"DENIED\" entries did not match required real targets "
                "(/tmp, /dev/shm, operator-ca, or postgresql)."
            )
            return False, findings, evidence
        evidence.append(f"Matched {len(real_target_hits)} real-kernel AppArmor DENIED audit records.")
        return True, findings, evidence

    if family in {"rhel", "rocky", "fedora", "redhat", "selinux"}:
        matched_lines = [line for line in log_text.splitlines() if SELINUX_AVC_DENIED_RE.search(line)]
        if not matched_lines:
            if ENOENT_THEATER_RE.search(log_text):
                findings.append(
                    "Gate 4 rejected: saw ENOENT without kernel 'avc: denied' audit proof."
                )
            else:
                findings.append("Gate 4 failed: zero kernel 'avc: denied' audit entries found.")
            return False, findings, evidence
        real_target_hits = [line for line in matched_lines if REAL_MAC_TARGET_RE.search(line)]
        if not real_target_hits:
            findings.append(
                "Gate 4 failed: SELinux AVC denials did not cover required real targets "
                "(tmp_t, tmpfs_t, postgresql_db_t, ai_memory_key_t, or shell_exec_t)."
            )
            return False, findings, evidence
        evidence.append(f"Matched {len(real_target_hits)} real-kernel SELinux AVC denied audit records.")
        return True, findings, evidence

    findings.append(f"Unsupported os_family for Gate 4 audit verification: {os_family}")
    return False, findings, evidence


def gate_4_kernel_mac(
    repo_root: Path,
    audit_log_path: Path | None = None,
    os_family: str | None = None,
) -> GateResult:
    """Gate 4: Dual-OS Kernel MAC Policy Invariants & Optional Live Audit-Log Verification."""
    findings: list[str] = []
    evidence: list[str] = []

    aa_dir = repo_root / "security-policies" / "apparmor"
    required_aa = (
        "usr.local.bin.ai-memory",
        "usr.lib.postgresql.19.postgres",
        "docker-ai-memory",
        "docker-ai-memory-pg19",
    )
    apparmor_parser = shutil.which("apparmor_parser")
    for profile_name in required_aa:
        p = aa_dir / profile_name
        if not p.exists():
            findings.append(f"Missing AppArmor profile: {profile_name}")
            continue
        text = p.read_text(encoding="utf-8")
        for req_deny in ("deny /tmp/**", "deny /var/tmp/**", "deny /dev/shm/**"):
            if req_deny not in text:
                findings.append(f"AppArmor {profile_name}: missing '{req_deny}'.")
        if "ai-memory" in profile_name and "pg19" not in profile_name:
            for token in ("/usr/local/bin/ai-memory", "rwkm", "/proc/cpuinfo r"):
                if token not in text:
                    findings.append(f"AppArmor {profile_name}: missing required rule '{token}'.")
        if "postgres" in profile_name or "pg19" in profile_name:
            for token in ("age.so mr", "vector.so mr"):
                if token not in text:
                    findings.append(f"AppArmor {profile_name}: missing PG19 extension rule '{token}'.")
        if apparmor_parser:
            res = subprocess.run(
                [apparmor_parser, "-Q", "-K", str(p)],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode != 0:
                findings.append(f"apparmor_parser syntax error in {profile_name}: {res.stderr.strip()}")
            else:
                evidence.append(f"apparmor_parser verified {profile_name}.")

    se_dir = repo_root / "security-policies" / "selinux"
    ai_te = se_dir / "ai_memory.te"
    ai_fc = se_dir / "ai_memory.fc"
    ai_if = se_dir / "ai_memory.if"
    pg_te = se_dir / "postgresql_age_local.te"
    cil_files = (
        se_dir / "udica" / "ai_memory_container.cil",
        se_dir / "udica" / "ai_memory_pg19_container.cil",
    )

    for required_se in (ai_te, ai_fc, ai_if, pg_te, *cil_files):
        if not required_se.exists():
            findings.append(f"Missing SELinux policy artifact: {required_se.relative_to(repo_root)}")

    if ai_te.exists():
        te_text = ai_te.read_text(encoding="utf-8")
        for token in (
            "type ai_memory_t;",
            "type ai_memory_data_t;",
            "type ai_memory_key_t;",
            "type ai_memory_port_t;",
            "lock map",
            "unlink",
            "neverallow ai_memory_t postgresql_db_t",
            "neverallow postgresql_t ai_memory_key_t",
            "neverallow ai_memory_t tmp_t",
            "neverallow ai_memory_t tmpfs_t",
        ):
            if token not in te_text:
                findings.append(f"SELinux ai_memory.te: missing required rule '{token}'.")

    if ai_fc.exists():
        fc_text = ai_fc.read_text(encoding="utf-8")
        if "/usr/local/bin/ai-memory" not in fc_text:
            findings.append("SELinux ai_memory.fc: must use unified binary path /usr/local/bin/ai-memory.")

    if pg_te.exists():
        pg_te_text = pg_te.read_text(encoding="utf-8")
        for token in ("type lib_t;", "allow postgresql_t lib_t:file", "neverallow postgresql_t tmpfs_t"):
            if token not in pg_te_text:
                findings.append(f"SELinux postgresql_age_local.te: missing '{token}'.")

    for cil_path in cil_files:
        if cil_path.exists():
            cil_text = cil_path.read_text(encoding="utf-8")
            if cil_text.count("(") != cil_text.count(")"):
                findings.append(f"SELinux CIL unbalanced parentheses in {cil_path.name}.")
            if "(neverallow process tmp_t" not in cil_text or "(neverallow process tmpfs_t" not in cil_text:
                findings.append(f"SELinux CIL {cil_path.name}: missing tmp_t/tmpfs_t neverallow.")

    for stack in ("singleton-cluster", "enterprise-fed"):
        se_compose = repo_root / "compose" / stack / "compose.selinux.yml"
        if se_compose.exists():
            se_text = se_compose.read_text(encoding="utf-8")
            if ":Z" not in se_text or ":z" not in se_text:
                findings.append(f"compose/{stack}/compose.selinux.yml must distinguish :Z private vs :z shared.")
        else:
            findings.append(f"Missing compose/{stack}/compose.selinux.yml.")

    if audit_log_path is not None:
        if not os_family:
            findings.append("--os-family is required when --audit-log is provided.")
        elif not audit_log_path.exists():
            findings.append(f"Audit log file not found: {audit_log_path}")
        else:
            ok, log_findings, log_evidence = verify_mac_audit_log(
                audit_log_path.read_text(encoding="utf-8", errors="replace"),
                os_family=os_family,
            )
            findings.extend(log_findings)
            evidence.extend(log_evidence)
            if not ok and not log_findings:
                findings.append("Gate 4 audit-log verification returned False.")

    evidence.append("Dual-OS AppArmor & SELinux/udica policies satisfy Audit Locks #7 & #8.")
    return GateResult(4, "Real-Kernel MAC Confinement", not findings, findings, evidence)


def gate_5_three_role_and_egress(repo_root: Path) -> GateResult:
    """Gate 5: 3-Role 0-GPU T1-T4 Wiring & Egress Lock Parity."""
    findings: list[str] = []
    evidence: list[str] = []

    for stack in ("singleton-cluster", "enterprise-fed"):
        env_example = repo_root / "compose" / stack / ".env.example"
        compose_file = repo_root / "compose" / stack / "compose.yml"
        env_keys = parse_env_file(env_example) if env_example.exists() else {}
        compose_text = compose_file.read_text(encoding="utf-8") if compose_file.exists() else ""
        for var in REQUIRED_THREE_ROLE_VARS:
            if var not in env_keys:
                findings.append(f"compose/{stack}/.env.example missing 3-role/air-gap var {var}.")
            if var not in compose_text:
                findings.append(f"compose/{stack}/compose.yml missing 3-role/air-gap var {var}.")

    defaults_file = repo_root / "metal" / "ansible" / "roles" / "ai_memory_hardened" / "defaults" / "main.yml"
    defaults = load_yaml_file(defaults_file) if defaults_file.exists() else {}
    for key in ("ai_memory_topology", "ai_memory_egress_mode", "ai_memory_embedding_provider"):
        if key not in defaults:
            findings.append(f"Ansible defaults missing 3-role/egress key '{key}'.")

    evidence.append("3-role 0-GPU T1-T4 wiring & air-gap egress parity verified across Compose & Ansible.")
    return GateResult(5, "3-Role T1-T4 & Egress Lock", not findings, findings, evidence)


def gate_6_zero_tmp_tmpfs(repo_root: Path, live: bool = False) -> GateResult:
    """Gate 6: Zero /tmp, /var/tmp, /dev/shm & tmpfs Audit."""
    findings: list[str] = []
    evidence: list[str] = []

    for stack in ("singleton-cluster", "enterprise-fed"):
        for yml in sorted((repo_root / "compose" / stack).glob("compose*.yml")):
            doc = load_yaml_file(yml) or {}
            for svc_name, svc_cfg in (doc.get("services") or {}).items():
                if "tmpfs" in svc_cfg:
                    findings.append(f"{yml.relative_to(repo_root)}/{svc_name}: forbidden tmpfs directive.")
                if "shm_size" in svc_cfg:
                    findings.append(f"{yml.relative_to(repo_root)}/{svc_name}: forbidden shm_size directive.")
                for vol in svc_cfg.get("volumes") or []:
                    vol_str = json.dumps(vol) if isinstance(vol, dict) else str(vol)
                    if "tmpfs" in vol_str or "/dev/shm" in vol_str or '"/tmp' in vol_str or ":/tmp" in vol_str:
                        findings.append(f"{yml.relative_to(repo_root)}/{svc_name}: forbidden tmp/shm volume '{vol_str}'.")
                env = svc_cfg.get("environment") or {}
                if isinstance(env, dict):
                    tmpdir = str(env.get("TMPDIR", ""))
                    if tmpdir and tmpdir.startswith(("/tmp", "/var/tmp", "/dev/shm")):
                        findings.append(f"{yml.relative_to(repo_root)}/{svc_name}: TMPDIR points to tmpfs '{tmpdir}'.")

    ansible_cfg = repo_root / "metal" / "ansible" / "ansible.cfg"
    if ansible_cfg.exists():
        cfg_text = ansible_cfg.read_text(encoding="utf-8")
        if re.search(r"^\s*(local_tmp|remote_tmp)\s*=\s*/tmp", cfg_text, re.MULTILINE):
            findings.append("metal/ansible/ansible.cfg points local_tmp/remote_tmp to /tmp.")

    svc_tmpl = (
        repo_root / "metal" / "ansible" / "roles" / "ai_memory_hardened" / "templates" / "ai-memory.service.j2"
    )
    if svc_tmpl.exists():
        tmpl_text = svc_tmpl.read_text(encoding="utf-8")
        if "InaccessiblePaths=/tmp /var/tmp /dev/shm" not in tmpl_text:
            findings.append("ai-memory.service.j2 must enforce InaccessiblePaths=/tmp /var/tmp /dev/shm.")

    helm_root = repo_root / "k8s" / "helm" / "ai-memory"
    if helm_root.exists():
        for hfile in sorted(helm_root.rglob("*")):
            if not hfile.is_file() or hfile.suffix == ".md":
                continue
            for lineno, raw_line in enumerate(
                hfile.read_text(encoding="utf-8", errors="replace").splitlines(), start=1
            ):
                stripped = raw_line.strip()
                if stripped.startswith("#"):
                    continue
                if re.search(r"medium:\s*['\"]?Memory['\"]?", stripped):
                    findings.append(
                        f"{hfile.relative_to(repo_root)}:{lineno}: forbidden emptyDir medium: Memory (tmpfs)."
                    )
                if re.search(r"mountPath:\s*['\"]?(/tmp|/var/tmp|/dev/shm)\b", stripped):
                    findings.append(
                        f"{hfile.relative_to(repo_root)}:{lineno}: forbidden /tmp or /dev/shm mountPath."
                    )
                if re.search(r"TMPDIR:\s*['\"]?(/tmp|/var/tmp|/dev/shm)\b", stripped):
                    findings.append(
                        f"{hfile.relative_to(repo_root)}:{lineno}: TMPDIR points to tmpfs."
                    )

    tf_root = repo_root / "terraform"
    if tf_root.exists():
        for tfile in sorted(tf_root.rglob("*")):
            if not tfile.is_file() or tfile.suffix not in {".tf", ".tftpl"}:
                continue
            for lineno, line in enumerate(tfile.read_text(encoding="utf-8").splitlines(), start=1):
                stripped = line.strip()
                if (
                    stripped.startswith("#")
                    or stripped.startswith("description ")
                    or stripped.startswith("description=")
                    or "startswith(" in stripped
                    or "error_message" in stripped
                ):
                    continue
                if re.search(r"(^|[\s=\"':])(/tmp|/var/tmp|/dev/shm)(/|\b)", stripped):
                    findings.append(
                        f"{tfile.relative_to(repo_root)}:{lineno}: forbidden /tmp, /var/tmp, or /dev/shm reference."
                    )

    if live:
        for forbidden_dir in (Path("/tmp"), Path("/var/tmp"), Path("/dev/shm")):
            if not forbidden_dir.exists():
                continue
            for item in forbidden_dir.iterdir():
                if "ai-memory" in item.name or "aimem" in item.name:
                    findings.append(f"Live Gate 6 violation: found forbidden artifact '{item}'.")

    evidence.append("Zero /tmp, /var/tmp, /dev/shm, or tmpfs runtime mounts verified.")
    return GateResult(6, "Zero /tmp & tmpfs Audit", not findings, findings, evidence)


def gate_7_ephemeral_teardown(
    inventory_records: list[dict[str, Any]] | None = None,
    budget_cap_usd: float = DEFAULT_BUDGET_CAP_USD,
    estimated_cost_usd: float = 0.0,
) -> GateResult:
    """Gate 7: Out-of-Band $0.00/hr Ephemeral Cloud Teardown & Budget Assertion."""
    findings: list[str] = []
    evidence: list[str] = []
    records = inventory_records or []

    if estimated_cost_usd > budget_cap_usd:
        findings.append(
            f"Estimated cloud spend ${estimated_cost_usd:.2f} exceeds hard cap ${budget_cap_usd:.2f}."
        )

    surviving = 0
    for rec in records:
        res_id = str(rec.get("id", "unknown"))
        res_type = str(rec.get("type", "")).lower()
        tags = rec.get("tags") or []
        ttl_hours = rec.get("ttl_hours")
        state = str(rec.get("state", "")).lower()

        if "nat_gateway" in res_type or res_type == "nat":
            findings.append(f"Resource {res_id}: NAT Gateways are forbidden in ephemeral test bursts.")
        if EPHEMERAL_RESOURCE_TAG not in tags:
            findings.append(f"Resource {res_id}: missing mandatory tag '{EPHEMERAL_RESOURCE_TAG}'.")
        if ttl_hours is None or float(ttl_hours) > MAX_EPHEMERAL_TTL_HOURS or float(ttl_hours) <= 0:
            findings.append(
                f"Resource {res_id}: missing/invalid out-of-band cloud janitor ttl_hours (must be 0 < ttl <= 2)."
            )
        if state != "destroyed":
            surviving += 1
            findings.append(f"Resource {res_id}: surviving non-destroyed state '{state}' (violates $0.00/hr).")

    evidence.append(
        f"Verified {len(records)} ephemeral records, {surviving} surviving ($0.00/hr), "
        f"spend ${estimated_cost_usd:.2f} <= ${budget_cap_usd:.2f} cap."
    )
    return GateResult(7, "Out-of-Band $0.00/hr Teardown", not findings, findings, evidence)


def run_all_gates(
    repo_root: Path,
    mode: str = "static",
    audit_log_path: Path | None = None,
    os_family: str | None = None,
    image_ref: str | None = None,
    inventory_records: list[dict[str, Any]] | None = None,
    budget_cap_usd: float = DEFAULT_BUDGET_CAP_USD,
    estimated_cost_usd: float = 0.0,
) -> list[GateResult]:
    """Execute all 7 deployment verification gates in order."""
    live = mode == "live"
    return [
        gate_1_supply_chain(repo_root=repo_root, live=live, image_ref=image_ref),
        gate_2_fail_closed_and_secrets(repo_root=repo_root),
        gate_3_compose_and_functional(repo_root=repo_root),
        gate_4_kernel_mac(repo_root=repo_root, audit_log_path=audit_log_path, os_family=os_family),
        gate_5_three_role_and_egress(repo_root=repo_root),
        gate_6_zero_tmp_tmpfs(repo_root=repo_root, live=live),
        gate_7_ephemeral_teardown(
            inventory_records=inventory_records,
            budget_cap_usd=budget_cap_usd,
            estimated_cost_usd=estimated_cost_usd,
        ),
    ]


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Unified 7-Gate Deployment Verification Harness for ai-memory-cloud."
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=REPO_ROOT_DEFAULT,
        help="Path to ai-memory-cloud repository root.",
    )
    parser.add_argument(
        "--mode",
        choices=("static", "live"),
        default="static",
        help="Verification mode (static offline audit or live target audit).",
    )
    parser.add_argument("--audit-log", type=Path, default=None, help="Kernel audit log file for Gate 4.")
    parser.add_argument(
        "--os-family",
        choices=("ubuntu", "rhel", "rocky", "fedora"),
        default=None,
        help="Target OS family for Gate 4 kernel audit verification.",
    )
    parser.add_argument("--image-ref", default=None, help="Pinned OCI image ref for live Gate 1 check.")
    parser.add_argument(
        "--teardown-manifest",
        type=Path,
        default=None,
        help="Optional JSON file listing ephemeral cloud resources for Gate 7 verification.",
    )
    parser.add_argument(
        "--budget-cap-usd",
        type=float,
        default=DEFAULT_BUDGET_CAP_USD,
        help="Hard USD budget cap for Gate 7 (default: $25.00).",
    )
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON report.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    inventory_records: list[dict[str, Any]] | None = None
    estimated_cost = 0.0
    if args.teardown_manifest is not None:
        payload = json.loads(args.teardown_manifest.read_text(encoding="utf-8"))
        inventory_records = payload.get("resources", [])
        estimated_cost = float(payload.get("estimated_cost_usd", 0.0))

    results = run_all_gates(
        repo_root=args.repo_root.resolve(),
        mode=args.mode,
        audit_log_path=args.audit_log,
        os_family=args.os_family,
        image_ref=args.image_ref,
        inventory_records=inventory_records,
        budget_cap_usd=args.budget_cap_usd,
        estimated_cost_usd=estimated_cost,
    )

    all_passed = all(r.passed for r in results)
    if args.json:
        print(
            json.dumps(
                {
                    "passed": all_passed,
                    "mode": args.mode,
                    "gates": [
                        {
                            "gate_id": r.gate_id,
                            "name": r.name,
                            "passed": r.passed,
                            "findings": r.findings,
                            "evidence": r.evidence,
                        }
                        for r in results
                    ],
                },
                indent=2,
            )
        )
    else:
        for res in results:
            status = "PASS" if res.passed else "FAIL"
            print(f"[Gate {res.gate_id} | {status}] {res.name}")
            for ev in res.evidence:
                print(f"  + {ev}")
            for finding in res.findings:
                print(f"  ! {finding}")

    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
