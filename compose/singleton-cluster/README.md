<!--
Copyright 2026 AlphaOne LLC
SPDX-License-Identifier: Apache-2.0
-->

# `singleton-cluster` — Zero-Clone Turnkey Compose Stack (SQLite + WAL, 0 GPU)

Global Config Type 1 for developers, CI harnesses, edge nodes, and single-host agent swarms (1–50 agents). Ships **`--profile full` (`106` tools)** + **Batman Mode (Forms 1–7)** with **0 GPU required**, pinned `@sha256:` digests, read-only rootfs, RO runtime leaf certs, and zero `/tmp`/`tmpfs`.

> **Single-Writer Invariant:** SQLite WAL (`AI_MEMORY_DB_SYNCHRONOUS=FULL`) MUST run with **`replicas: 1`** on local block SSD/NVMe (`ReadWriteOnce`). Never mount `/data` over multi-writer NFS/EFS/SMB. For multi-replica HA, use [`../enterprise-fed/`](../enterprise-fed/README.md).

## 60-Second Zero-to-Proof Quickstart

```bash
cd compose/singleton-cluster

# 1. Mint isolated operator CA (0700, never mounted), RO leaf TLS certs,
#    2770 disk-backed data dirs, and 0600 .env (>=32-char API key):
python3 bootstrap.py

# 2. Boot with pinned immutable digest (zero repo clone of ai-memory-mcp):
docker compose --env-file ../../digests/v1.0.4.env --env-file .env up -d
```

### Kernel MAC Overlays (Linux Enforcing)
- **Ubuntu 24.04 LTS (AppArmor Enforcing):**
  ```bash
  sudo apparmor_parser -r -W ../../security-policies/apparmor/docker-ai-memory
  docker compose --env-file ../../digests/v1.0.4.env --env-file .env \
    -f compose.yml -f compose.apparmor.yml up -d
  ```
- **RHEL 9 / Rocky 9 LTS & Fedora (Podman + SELinux Enforcing `:Z`/`:z`):**
  ```bash
  sudo semodule -i ../../security-policies/selinux/udica/ai_memory_container.cil
  podman compose --env-file ../../digests/v1.0.4.env --env-file .env \
    -f compose.yml -f compose.selinux.yml up -d
  ```

### Optional Curator Daemon
```bash
docker compose --env-file ../../digests/v1.0.4.env --env-file .env --profile curator up -d
```

## Upgrading Existing `v1.0.4` (`aimem`) Volumes to `65532:0` (`v1.0.5+` / Distroless)

```bash
sudo python3 migrate_uid.py ./data --dry-run
sudo python3 migrate_uid.py ./data
```

This enforces `65532:0` ownership, `2770` setgid directories (`umask 0007`, OpenShift `restricted-v2` compatible), and relocates any legacy `$HOME` embedder cache into `./data/cache`.

## 3-Role 0-GPU Wiring (`T1–T4`) & Air-Gap Mirrors

Edit `.env` (mode `0600`) to select your topology:
- **T1 (`T1-external-cloud`):** External OpenAI-compatible gateway (OpenRouter/OpenAI/etc.) over HTTPS.
- **T2 (`T2-hybrid`, default):** Built-in offline CPU embeddings + optional external LLM gateway.
- **T3 (`T3-internal-airgap`):** Internal datacenter HTTPS/mTLS inference (`AI_MEMORY_EGRESS_MODE=air-gapped-internal`, 0 public internet).
- **T4 (`T4-colocated-rack`):** Same-host / same-rack co-location.
- **Air-Gap Registry & Custom CA:** Override `REGISTRY_PREFIX` (e.g., `registry.corp.internal:5000`) and `SSL_CERT_FILE`.

> **Honest FIPS 140-3 Disclosure:** `v1.0.4`/`v1.0.5` images use non-FIPS `ring` on Debian 12 (`FIPS_DISCLOSURE=non-fips-ring-debian12`). Do not claim FedRAMP SC-13 until the post-`v1.2.4` `aws-lc-fips` + UBI 9 track ships.
