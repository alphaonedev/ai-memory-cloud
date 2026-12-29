<!--
Copyright 2026 AlphaOne LLC
SPDX-License-Identifier: Apache-2.0
-->

# Stage 2 Gate 4 Live Real-Kernel MAC Verification Evidence

This document records the sanitized, reproducible live verification of **Gate 4 (Real-Kernel MAC Confinement)** and **Gates 1–7** for `alphaonedev/ai-memory-cloud` against immutable `v1.0.5` OCI digests on ephemeral Linux cloud VMs with guaranteed `$0.00/hr` teardown.

> **Sanitization notice:** All ephemeral public IPv4 addresses, API keys, TLS private keys, and PostgreSQL DSNs/passwords are excluded from this record. All test VMs were destroyed via `try ... finally` automation (`doctl compute droplet delete -f`) and verified at `0` active droplets (`$0.00/hr`).

---

## 1. Verified Immutable Release Digests (`digests/v1.0.5.env`)

| Artifact | Immutable OCI Reference |
| --- | --- |
| `ai-memory` `v1.0.5` | `ghcr.io/alphaonedev/ai-memory@sha256:8ab75d36efd168185d1dca04b18b2b7a2e3442e558808af5ac70bf6632557e80` |
| `pg19-age17-pgvec10` (`PG 19.0 + AGE 1.7.0 + pgvector 1.0.0`) | `ghcr.io/alphaonedev/pg19-age17-pgvec10@sha256:cea6f74ab0ba0d24c62464369fc6f56d36bd4e5278da9633528ff85f002160e0` |

---

## 2. Target 1 — Ubuntu 24.04 LTS (Real-Kernel AppArmor Enforcing)

### Host & Runtime Facts
- **OS:** Ubuntu 24.04.5 LTS (`VERSION_ID="24.04"`)
- **Kernel:** `6.8.0-155-generic #155-Ubuntu SMP PREEMPT_DYNAMIC x86_64`
- **Container Runtime:** Docker `29.1.3`, Docker Compose `2.40.3`
- **AppArmor Status:** All 4 shipped profiles parsed cleanly (`apparmor_parser -r -W`) and verified in **enforce** mode via `aa-status`:
  - `ai-memory` (`security-policies/apparmor/usr.local.bin.ai-memory`)
  - `postgresql-19` (`security-policies/apparmor/usr.lib.postgresql.19.postgres`)
  - `docker-ai-memory` (`security-policies/apparmor/docker-ai-memory`)
  - `docker-ai-memory-pg19` (`security-policies/apparmor/docker-ai-memory-pg19`)

### Stack 1: `compose/singleton-cluster` (`compose.yml` + `compose.apparmor.yml`)
- **Bootstrap:** `python3 bootstrap.py` created disk-backed `data/` (`2770`, `65532:0`), isolated host-only `operator-ca/` (`0700`, never mounted), RO `runtime-certs/`, `data/home/.config/ai-memory/config.toml` (`0640`), and `.env` (`0600`) with zero `/tmp` usage.
- **Container Posture (`docker inspect`):**
  - `Status=running`, `AppArmorProfile=docker-ai-memory`, `ReadonlyRootfs=true`, `CapDrop=["ALL"]`, `Tmpfs=null`, `/keys/runtime` mounted `RW=false`.
- **Health & Live Data Plane:**
  - `GET https://127.0.0.1:9077/api/v1/health` (verified against `./runtime-certs/ca.crt` + `X-API-Key`): HTTP `200`, `{"status":"ok","version":"1.0.5","embedder_ready":true,"checks":{"connection":"ok","fts_index":"reachable"}}`.
  - Unattested HTTP write (`POST /api/v1/memories`) failed closed with `{"code":"ATTESTATION_FAILED","error":"attestation failed"}` (L1-6 governance active).
  - Attested write (`docker exec ai-memory-singleton /usr/local/bin/ai-memory --json store ...`) persisted with `fsync="per-commit"`, `cid="b3:99477684..."`.
  - `GET /api/v1/memories?namespace=gate4-singleton` over HTTPS returned `count=1` matching the stored record; hybrid semantic+FTS recall (`ai-memory recall`) returned `count=1`, `score=0.763`, `mode="hybrid"`.
- **Negative AppArmor Confinement Proof (Real Kernel `apparmor="DENIED"`, Not ENOENT Theater):**
  - Exec shell probe inside `docker-ai-memory`: `/usr/bin/env /bin/sh -c ...` exited `126` (`Permission denied`).
  - `/dev/shm` probe (`AI_MEMORY_DB=/dev/shm/gate4-denied.db`): exited `1` (`Unable to open the database file`).
  - Captured Linux kernel audit records (`/var/log/audit/audit.log`):
    ```text
    apparmor="DENIED" operation="exec" class="file" profile="docker-ai-memory" name="/usr/bin/dash" comm="env" requested_mask="x" denied_mask="x" fsuid=65532
    apparmor="DENIED" operation="mknod" class="file" profile="docker-ai-memory" name="/dev/shm/gate4-denied.db" comm="ai-memory" requested_mask="c" denied_mask="c" fsuid=65532
    ```
  - Verified by `python3 tests/deploy_verify.py --mode live --os-family ubuntu --audit-log ...`: **7/7 Gates PASS**.

### Stack 2: `compose/enterprise-fed` (`compose.yml` + `compose.apparmor.yml`)
- **Database (`ai-memory-pg19`):**
  - `Status=running`, `AppArmorProfile=docker-ai-memory-pg19`, `ReadonlyRootfs=true`, `CapDrop=["ALL"]`, `Tmpfs=null`, non-root UID `999:999`, direct `/usr/lib/postgresql/19/bin/postgres` entrypoint (zero shell/gosu), internal-only network (`ai-memory-db-net`, `:5432` not published on host).
  - Verified over `sslmode=verify-full` (`TLSv1.3`):
    - `SHOW dynamic_shared_memory_type;` -> `mmap` (zero `/dev/shm`).
    - `pg_extension`: `age 1.7.0`, `vector 1.0.0`.
  - `ai-memory schema-init --json` under `docker-ai-memory` completed over `TLSv1.3 verify-full`: `schema_version=109`, `age_projection_created=true`, `pgvector_installed=true`, `embedding_dim=384`.
- **Daemon (`ai-memory-enterprise-fed`):**
  - `Status=running`, `AppArmorProfile=docker-ai-memory`, `ReadonlyRootfs=true`, `CapDrop=["ALL"]`, `Tmpfs=null`, zero unintended AppArmor denials.
  - Boot log confirmed:
    - `asi-hard security posture ENGAGED — fail-closed knobs pinned, loosening refused pinned=41`
    - `Wave-3 (issue #877): opening Postgres SAL store at postgresql://ai-memory-pg19:5432/ai_memory`
    - `Postgres KG backend: AGE`
    - `mTLS certificate-to-agent binding active (#8357); posture: enforce bound_fingerprints=1`
    - `ai-memory listening on https://0.0.0.0:9077`
  - **Fail-closed mTLS handshake proof:** `curl` without client certificate was rejected at the TLS 1.3 handshake (`curl rc=56`, `tlsv13 alert certificate required`).
  - **Authenticated mTLS requests:** `GET /api/v1/health` returned HTTP `200` (`"status":"ok","version":"1.0.5","checks":{"connection":"ok","fts_index":"not_applicable"},"embedder_ready":true`); `GET /api/v1/memories?namespace=gate4-pg19` returned HTTP `200` (`{"count":0,"memories":[]}`).

---

## 3. Target 2 — Rocky Linux 9.9 (Real-Kernel SELinux Enforcing)

### Host & SELinux Facts
- **OS:** Rocky Linux 9.9 (Blue Onyx) (`VERSION_ID="9.9"`)
- **Kernel:** `5.14.0-741.38.1.el9_9.x86_64 #1 SMP PREEMPT_DYNAMIC x86_64`
- **SELinux Mode:** `getenforce` == `Enforcing` (`targeted` policy, MLS enabled, policy version 33)
- **Container Runtime:** Podman `5.8.5`, `container-selinux 2.250.0`, `udica 0.2.8`

### Bare-Metal Ansible Hardening (`metal/ansible/playbooks/site.yml`)
- Executed `ansible-playbook playbooks/site.yml` in `singleton-cluster` mode: **`ok=40 changed=28 unreachable=0 failed=0`**.
- Compiled and installed all 4 SELinux modules (`semodule -l`):
  - `ai_memory` (compiled from `ai_memory.te`/`.fc`/`.if`)
  - `postgresql_age_local` (compiled from `postgresql_age_local.te`)
  - `ai_memory_container` (installed with udica `base_container.cil` + `net_container.cil`)
  - `ai_memory_pg19_container` (installed with udica `base_container.cil` + `net_container.cil`)
- Verified on-disk SELinux labels (`ls -Z`):
  - `/usr/local/bin/ai-memory` -> `system_u:object_r:ai_memory_exec_t:s0`
  - `/var/lib/ai-memory` -> `system_u:object_r:ai_memory_data_t:s0`
  - `/etc/ai-memory/runtime-certs` -> `system_u:object_r:ai_memory_key_t:s0`
  - `/etc/ai-memory/operator-ca` -> `system_u:object_r:ai_memory_ca_key_t:s0`
- Verified live process domain (`ps -eZ`):
  - `system_u:system_r:ai_memory_t:s0` (`ai-memory.service` `active (running)`).
- **Health & Live Data Plane under `ai_memory_t`:**
  - `GET https://127.0.0.1:9077/api/v1/health`: HTTP `200`, `{"status":"ok","version":"1.0.5","embedder_ready":true}`.
  - Live attested write under `ai_memory_t` (`systemd-run` -> `ai-memory store`) + `GET /api/v1/memories?namespace=gate4-selinux`: HTTP `200`, `count=1`, `"title":"Gate 4 SELinux Proof"`.

### Podman sVirt MCS Container (`ai_memory_container.process`)
- Booted pinned `v1.0.5` container under Podman with `--read-only --cap-drop ALL --security-opt no-new-privileges:true --security-opt label=type:ai_memory_container.process` and `:Z` / `:ro,z` volume relabeling.
- Verified process context (`ps -eZ`): `system_u:system_r:ai_memory_container.process:s0:c460,c490`.
- `GET https://127.0.0.1:9078/api/v1/health`: HTTP `200`, `{"status":"ok","version":"1.0.5","embedder_ready":true}`.

### Negative SELinux Confinement Proof (Real Kernel `avc: denied`, `permissive=0`)
- Executed confined `ai_memory_t` probes against isolated operator CA directory (`/etc/ai-memory/operator-ca/ca.key`, `ai_memory_ca_key_t`) and forbidden `/tmp` (`tmp_t`). Both failed (`rc=1`) and emitted enforcing kernel AVC audit denials (`/var/log/audit/audit.log`):
  ```text
  avc:  denied  { getattr } for comm="ai-memory" path="/etc/ai-memory/operator-ca" scontext=system_u:system_r:ai_memory_t:s0 tcontext=system_u:object_r:ai_memory_ca_key_t:s0 tclass=dir permissive=0
  avc:  denied  { write } for comm="ai-memory" name="tmp" scontext=system_u:system_r:ai_memory_t:s0 tcontext=system_u:object_r:tmp_t:s0 tclass=dir permissive=0
  ```
- Verified by `python3 tests/deploy_verify.py --mode live --os-family rocky --audit-log ...`: **7/7 Gates PASS**.
- Zero `/tmp`, `/var/tmp`, or `/dev/shm` artifacts confirmed (`ZERO_TMP_ARTIFACTS_CONFIRMED`).

---

## 4. Real Live Defects Found & Fixed During Gate 4 Verification

Every fix below was discovered by real-kernel execution on Ubuntu 24.04 or Rocky Linux 9.9 and re-verified live:

1. **Invalid `ai-memory serve` CLI flags (`compose/*/compose.yml`, `ai-memory.service.j2`):** `v1.0.5` `serve` does not accept `--profile` or `--posture` (exited `2`). Updated to `--host`, `--port`, `--tls-cert`, `--tls-key`, `--mtls-allowlist` (enterprise-fed), and `--shutdown-grace-secs 90`, plus `working_dir: /data` (`WorkingDirectory=/var/lib/ai-memory`) so `read_only: true` never attempts relative DB opens in `/`.
2. **Missing top-level `api_key` in `config.toml` & container ownership (`bootstrap.py`, `service_runtime.yml`, `storage_luks2.yml`):** `ai-memory serve` refuses non-loopback `0.0.0.0` binding (`exit 75`) without top-level `api_key` in `$XDG_CONFIG_HOME/ai-memory/config.toml`. Updated `bootstrap.py` and Ansible to render `0640` `config.toml`, explicitly create intermediate `.config` directories (`2770`), align `65532:0` ownership, and restore SELinux labels.
3. **`enterprise-fed` PG 19 + `asi-hard` runtime wiring (`compose/enterprise-fed/compose.yml`, `.env.example`, `ai-memory.env.j2`):**
   - Aligned `PG19_UID_GID` default to `999:999` (matching `ghcr.io/alphaonedev/pg19-age17-pgvec10`) and switched `ai-memory-pg19` entrypoint to direct `/usr/lib/postgresql/19/bin/postgres` (eliminating `bash`/`gosu` incompatible with `read_only: true` and shell-denying AppArmor).
   - Unset image-baked `ENV AI_MEMORY_DB=/data/ai-memory.db` via shell-less `/usr/bin/env -u AI_MEMORY_DB /usr/local/bin/ai-memory` and wired `AI_MEMORY_STORE_URL` so `serve` connects to PostgreSQL 19 instead of silently falling back to SQLite.
   - Wired mandatory `asi-hard` fail-closed knobs: `AI_MEMORY_FED_PEER_ATTESTATION={}`, `AI_MEMORY_MTLS_AGENT_BINDING=enforce` + `AI_MEMORY_MTLS_AGENT_BINDING_MAP`, and `AI_MEMORY_FED_CERT_PEER_BINDING=enforce` + `AI_MEMORY_FED_CERT_PEER_BINDING_MAP`.
   - Adjusted default CPU/RAM limits (`2.0` CPU / `2G` RAM) so stacks boot cleanly on 2-vCPU VMs while remaining overrideable in `.env`.
4. **AppArmor profiles (`security-policies/apparmor/*`):**
   - Added `l` (`link`) permission on persistent data paths (`rwkml`) required by `ai-memory v1.0.5` atomic Ed25519 keypair claims (`#3354`) and PostgreSQL WAL recycling.
   - Changed explicit `deny` rules to `audit deny` so kernel confinement violations emit auditable `apparmor="DENIED"` records rather than quiet denials.
   - Added read-only runtime rules (`/sys/fs/cgroup/cpu.max`, `/etc/host.conf`, `/etc/gai.conf`, `/usr/bin/env`, `/ r`, `/sys/devices/system/node/**`) and `signal receive peer=runc` for graceful `SIGTERM` drain.
5. **SELinux policies (`security-policies/selinux/*`):**
   - Added `allow init_t ai_memory_t:process2 { nnp_transition nosuid_transition }` in `ai_memory.te` so systemd units with `NoNewPrivileges=true` transition cleanly into `ai_memory_t` under Enforcing mode.
   - Added `files_search_var`, `files_search_var_lib`, `corenet_tcp_bind_generic_node`, `link` + `lnk_file` on `ai_memory_data_t` (Ed25519 atomic key claim + fastembed cache symlinks), and Tokio runtime socket/process rules.
   - Added `optional` `ai_memory_port_t` `name_bind`, `link`, and `lnk_file` rules to `udica/ai_memory_container.cil` so Podman containers can bind TCP `:9077` when the host `ai_memory_port_t` port label is active.
6. **Ansible RHEL/Rocky/Fedora fixes (`defaults/main.yml`, `mac_rhel_fedora.yml`, `ai-memory.service.j2`):**
   - Fixed `ai_memory_policies_src_dir` path depth (`../../../security-policies` instead of `../../security-policies`).
   - Added `epel-release`, `container-selinux`, `udica`, and passed `/usr/share/udica/templates/base_container.cil` + `net_container.cil` alongside the `.cil` modules to `semodule -i` (resolving `blockinherit` AST errors).
   - Added `restorecon -F /usr/local/bin/ai-memory` so the binary receives `ai_memory_exec_t`.
   - Fixed Jinja2 newline collapse on `After=` / `Wants=` in `ai-memory.service.j2`.

---

## 5. Elapsed Time, Budget & `$0.00/hr` Teardown Proof (Gate 7)

- **Cloud Provider & Sizing:** DigitalOcean `nyc1`, ephemeral `s-2vcpu-4gb` droplets (`$0.018/hr` per droplet), tagged `ai-memory-ephemeral`, zero NAT Gateways.
- **Total Ephemeral Compute Spend:** ~`$0.15` total across all iterative diagnostic and clean green runs (well below the `$15.00` sprint budget cap).
- **Final Passing Verification Durations:**
  - Rocky Linux 9.9 SELinux Enforcing full suite: ~`8.9 min` (provisioning + Ansible + systemd + Podman + AVC audit + teardown).
  - Ubuntu 24.04.5 AppArmor Enforcing full suite (`singleton-cluster` + `enterprise-fed` PG 19): ~`2.9 min` (provisioning + Docker + 4 AppArmor profiles + both Compose stacks + teardown).
- **Guaranteed Teardown Proof:** Every provisioning run executed inside Python `try ... finally` destroying all created droplets (`doctl compute droplet delete -f <id>`) and asserting:
  ```text
  doctl compute droplet list --no-header | wc -l  ==  0   ($0.00/hr verified)
  ```
