<!--
Copyright 2026 AlphaOne LLC
SPDX-License-Identifier: Apache-2.0
-->

# ai-memory-cloud

**Bulletproof Linux-only deployment schemes for [`ai-memory`](https://github.com/alphaonedev/ai-memory-mcp)** — engineered for autonomous AI, AGI, and ASI infrastructure, hardened against autonomous AI NHI cyber attacks.

- **Live Executive Site:** https://alphaonedev.github.io/ai-memory-cloud/
- **Core Substrate:** https://alphaonedev.github.io/ai-memory-mcp/
- **Ratified 3×3 Specification:** [`alphaonedev/ai-memory-mcp#10854`](https://github.com/alphaonedev/ai-memory-mcp/issues/10854)
- **Live Verification Evidence:**
  - **Stage 2 — Real-Kernel MAC (Ubuntu 24.04 AppArmor + Rocky 9.9 SELinux, Compose + Ansible):** [`docs/gate4-live-evidence.md`](docs/gate4-live-evidence.md) (**VERIFIED LIVE**)
  - **Stage 3/4 — Kubernetes `PSS: restricted` Helm (`singleton-cluster` + `enterprise-fed` PG 19) & Top-5 Cloud Terraform on DOKS:** [`docs/stage3-k8s-terraform-live-evidence.md`](docs/stage3-k8s-terraform-live-evidence.md) (**VERIFIED LIVE**)

## Verification Status (`v1.0.5` Immutable Digests)

| Stage | Scope | Status | Evidence |
| --- | --- | --- | --- |
| **Stage 0** | `ai-memory v1.0.5` + `pg19-age17-pgvec10` immutable `@sha256:` digests pinned (`digests/v1.0.5.env`) | **SHIPPED & VERIFIED** | [`digests/v1.0.5.env`](digests/v1.0.5.env) |
| **Stage 1** | Turnkey Compose stacks (`singleton-cluster`, `enterprise-fed`), Dual-OS Ansible role, AppArmor/SELinux policies, 7-Gate harness | **VERIFIED** | [`tests/deploy_verify.py`](tests/deploy_verify.py) |
| **Stage 2** | Live Real-Kernel MAC Proof — Ubuntu 24.04 AppArmor Enforcing + Rocky Linux 9.9 SELinux Enforcing + Podman `udica` + `$0.00/hr` teardown | **VERIFIED LIVE** | [`docs/gate4-live-evidence.md`](docs/gate4-live-evidence.md) |
| **Stage 3 / 4** | Live DOKS `v1.36.6` `PSS: restricted` Helm Proof (`singleton-cluster` + `enterprise-fed` PG 19 + `asi-hard` + mTLS) + Top-5 Cloud Terraform + `$0.00/hr` teardown | **VERIFIED LIVE** | [`docs/stage3-k8s-terraform-live-evidence.md`](docs/stage3-k8s-terraform-live-evidence.md) |

## The 4 Concrete Artifacts (3×3 Audited, 5-Year Maintainable)

1. **2 Signed Multi-Arch OCI Images** *(built in `ai-memory-mcp`, pinned here by immutable `@sha256:` digest in [`digests/v1.0.5.env`](digests/v1.0.5.env))*:
   - `ghcr.io/alphaonedev/ai-memory@sha256:8ab75d36...` — Distroless Debian 12 (`amd64`/`arm64`, numeric `USER 65532:0`, `2770` setgid, zero shell, Sigstore OIDC + SPDX SBOM + air-gap `REGISTRY_PREFIX`).
   - `ghcr.io/alphaonedev/pg19-age17-pgvec10@sha256:cea6f74a...` — PostgreSQL 19.0 + pinned Apache AGE 1.7.0 (`c6b043d` + `06ce678d`) + pgvector 1.0.0, non-root, CloudNativePG-compatible, `dynamic_shared_memory_type=mmap` (zero `/dev/shm`), `hostssl` TLSv1.3.
2. **2 Zero-Clone Turnkey Compose Stacks (`compose/`)** — *Live Verified (Ubuntu 24.04 AppArmor & Rocky 9.9 SELinux)*:
   - `compose/singleton-cluster/` (SQLite + WAL, 60-second bootstrap, `--profile full`, Batman Mode Forms 1–7, 0 GPU).
   - `compose/enterprise-fed/` (PG 19 + `asi-hard`, Batman Mode Forms 1–7, mTLS, RO runtime leaf certs, internal DB network, 0 GPU).
3. **1 Hardened Dual-OS Ansible Role (`metal/ansible/`)** — *Live Verified (Rocky 9.9 SELinux Enforcing + Podman sVirt MCS)*:
   - **Ubuntu 24.04 LTS (AppArmor Enforcing)** + **RHEL 9 / Rocky 9 LTS & Fedora (SELinux Enforcing)** — runs identically on bare-metal datacenters (MaaS) and any vanilla AWS, GCP, Azure, or DigitalOcean Linux VM.
4. **1 Clean Enterprise Helm Chart (`k8s/helm/ai-memory/`) + Top-5 Cloud Terraform Modules (`terraform/`)** — *Live Verified on DigitalOcean Kubernetes (DOKS `v1.36.6`, `PSS: restricted`)*:
   - K8s `PSS: restricted` + OpenShift `restricted-v2`, built-in PG 19 StatefulSet & external CloudNativePG hook, default-deny `NetworkPolicy`, PDB, air-gap `HF_HUB_OFFLINE`, and Top-5 Terraform modules (`digitalocean`, `aws`, `gcp`, `azure`, `bare-metal`).

## Top-5 Global End-User-Base Cap (Anti-Sprawl Governance)

`ai-memory-cloud` caps support strictly to the **5 largest Linux deployment frameworks by global organization, government, and developer end-user base** (hard ceiling: never >10 surfaces):
1. **Docker / OCI Distroless + Docker Compose**
2. **Podman (Rootless OCI + SELinux)**
3. **Kubernetes + Helm (EKS / GKE / AKS / DOKS / OpenShift)**
4. **Ubuntu 24.04 LTS (AppArmor) + RHEL 9 / Rocky 9 LTS (SELinux)**
5. **Ansible (Bare-Metal MaaS + Top-5 Cloud Linux Terraform: DigitalOcean, AWS, GCP, Azure, Bare-Metal)**

Any future net addition requires proven end-user base mass and triggers a mandatory **net subtraction or net replacement** review — zero mission creep, zero unmaintained sprawl.

## License

Apache License 2.0 — Copyright 2026 AlphaOne LLC.
