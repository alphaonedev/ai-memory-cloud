<!--
Copyright 2026 AlphaOne LLC
SPDX-License-Identifier: Apache-2.0
-->

# `enterprise-fed` — Full 9 Yards Turnkey Compose Stack (PG 19 + AGE 1.7 + pgvector 1.0, 0 GPU)

Global Config Type 2 for Fortune 500, Federal/Gov, regulated multi-tenant, and HA swarm deployments. Delivers **`asi-hard` (`32/32`)**, **Batman Mode (Forms 1–7)**, **mTLS**, **4-role PostgreSQL separation**, **`--profile full` (`106` tools)**, and **`doctor --posture enterprise-federation` (`25/25`)** with **0 GPU required**.

## Non-Negotiable Security Locks Enforced

1. **PG 19 Zero-`/dev/shm` Lock (#1):** `ai-memory-pg19` enforces `dynamic_shared_memory_type=mmap`, disk-backed `unix_socket_directories=/var/lib/postgresql/run`, `ssl=on` (`TLSv1.3` + `hostssl`), non-root `26:26` (CloudNativePG-compatible), `cap_drop: [ALL]`, and `read_only: true` — zero `/dev/shm`, zero `/tmp`, zero `tmpfs`.
2. **RO-Only Runtime Leaf Certs (#2):** Runtime containers mount ONLY leaf certificates and verification public keys as `:ro` (`/keys/runtime:ro`, `/etc/postgresql/tls:ro`). Operator and CA private keys MUST live strictly in an isolated host `0700` directory or external KMS/HSM/Vault.
3. **Immutable Supply Chain & Air-Gap Kit (#3):** Both images pin immutable `@sha256:` digests from `digests/v1.0.5.env` (currently `digests/v1.0.4.env` carries `UPGRADE_TARGET=v1.0.5` pending Stage 2 publish of `ai-memory-pg19`). Override `REGISTRY_PREFIX` and `SSL_CERT_FILE` for air-gapped mirrors.
4. **Network Isolation:** `ai-memory-pg19` attaches strictly to the `internal: true` bridge `ai-memory-db-net` — TCP `:5432` is never exposed to the host or external interfaces.

## Boot & Verification

```bash
cd compose/enterprise-fed

# 1. Stage 0600 .env from .env.example with KMS-injected credentials and RO runtime certs
cp .env.example .env && chmod 0600 .env

# 2. Boot with pinned digests (once v1.0.5 digests/v1.0.5.env lands):
docker compose --env-file ../../digests/v1.0.5.env --env-file .env up -d

# Ubuntu 24.04 AppArmor Enforcing overlay:
docker compose --env-file ../../digests/v1.0.5.env --env-file .env \
  -f compose.yml -f compose.apparmor.yml up -d

# RHEL 9 / Rocky 9 / Fedora Podman SELinux Enforcing overlay (:Z private / :z shared):
podman compose --env-file ../../digests/v1.0.5.env --env-file .env \
  -f compose.yml -f compose.selinux.yml up -d
```

### Verify Full Posture (`doctor 25/25` + 7 Gates)
```bash
python3 ../../tests/deploy_verify.py --mode live \
  --target-url https://127.0.0.1:9077 --profile enterprise-fed
```

> **Honest FIPS 140-3 Disclosure (Audit Lock #9):** `v1.0.4` and `v1.0.5` binaries use non-FIPS `ring`/Debian 12 (`FIPS_DISCLOSURE=non-fips-ring-debian12`). Do not claim FedRAMP SC-13 / FIPS 140-3 until the post-`v1.2.4` `aws-lc-fips` + UBI 9 add-on ships.
