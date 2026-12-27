<!--
Copyright 2026 AlphaOne LLC
SPDX-License-Identifier: Apache-2.0
-->

# Unified Dual-OS Hardened Ansible Role (`metal/ansible/`)

One clean, idempotent Ansible role (`roles/ai_memory_hardened/`) that provisions and hardens **`ai-memory`** identically on **bare-metal datacenter racks (MaaS)** AND any vanilla **AWS, GCP, Azure, or DigitalOcean Linux VM** — eliminating multi-cloud Packer AMI CVE rot.

## Supported LTS Operating Systems (Audit Lock #6)

| OS Family | Kernel MAC | Firewall & Audit | Global Modes |
|---|---|---|---|
| **Ubuntu 24.04 LTS (Noble)** | **AppArmor Enforcing** (`usr.local.bin.ai-memory`, `usr.lib.postgresql.19.postgres`, `docker-ai-memory*`) | **UFW** default-deny in/out + `auditd` | `enterprise-fed` · `singleton-cluster` |
| **RHEL 9 / Rocky 9 LTS & Fedora** | **SELinux Enforcing** (`ai_memory.te/.fc/.if`, `postgresql_age_local.te`, `lib_t` on `age.so`/`vector.so`, Podman `udica` `.cil`) | **`firewalld`** strict zone + `auditd` | `enterprise-fed` · `singleton-cluster` |

## Hardened Controls Applied

- **Fail-Closed Secrets Preflight:** Refuses to run unless `ai_memory_api_key` (`>=32` chars) is injected via Ansible Vault or external KMS, and (for `enterprise-fed`) `ai_memory_pg_url` mandates `sslmode=verify-full`.
- **CIS Level 1 Hardening:** Kernel sysctl (`kptr_restrict`, `ptrace_scope=2`, `unprivileged_bpf_disabled=1`, `rp_filter=1`) + SSH key-only hardening (`PermitRootLogin no`, `PasswordAuthentication no`).
- **LUKS2 Persistent NVMe Layout:** Optional Argon2id + AES-XTS-Plain64 512-bit LUKS2 volume mounted `nodev,nosuid,noexec`, with `65532:0` (`2770` setgid) data/cache/scratch dirs and `0700` operator CA directory completely inaccessible to the runtime systemd service (`InaccessiblePaths=/tmp /var/tmp /dev/shm /etc/ai-memory/operator-ca`).
- **PostgreSQL 19 `mmap` Lock:** `dynamic_shared_memory_type = mmap` + disk-backed `unix_socket_directories` + `TLSv1.3` `hostssl`.

## Usage

```bash
cd metal/ansible

# Syntax check (offline)
ansible-playbook -i inventory/example.ini playbooks/site.yml --syntax-check

# Provision bare-metal MaaS or cloud Linux VMs with Vault-encrypted secrets
ansible-playbook -i inventory/production.ini playbooks/site.yml \
  --ask-vault-pass -e @secrets.vault.yml
```

Select mode per host or group via `ai_memory_mode: enterprise-fed` (default) or `ai_memory_mode: singleton-cluster`.

> **v1.3.0 Bare-Metal Hyperscale Note (Audit Lock #10):** Dedicated `mlock` / 1 GB hugepages / NUMA / runtime AVX2-AVX512-NEON tuning for 20M–60M in-RAM HNSW (`#17`) is reserved for the separate `v1.3.0` MaaS profile and kept strictly out of `cap_drop: ALL` container defaults.
