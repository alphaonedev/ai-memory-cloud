# ai-memory-cloud

**Bulletproof Linux-only deployment schemes for [`ai-memory`](https://github.com/alphaonedev/ai-memory-mcp)** — engineered for autonomous AI, AGI, and ASI infrastructure, hardened against autonomous AI NHI cyber attacks.

- **Live Executive Site:** https://alphaonedev.github.io/ai-memory-cloud/
- **Core Substrate:** https://alphaonedev.github.io/ai-memory-mcp/
- **Ratified 3×3 Specification:** [`alphaonedev/ai-memory-mcp#10854`](https://github.com/alphaonedev/ai-memory-mcp/issues/10854)

## The 4 Concrete Artifacts (3×3 Audited, 5-Year Maintainable)

1. **2 Signed Multi-Arch OCI Images** *(built in `ai-memory-mcp`, pinned here by immutable `@sha256:` digest)*:
   - `ghcr.io/alphaonedev/ai-memory:<ver>` — Distroless Debian 12 (`amd64`/`arm64`, numeric `USER 65532:0`, `2770` setgid, zero shell, native mTLS CLI probe, Sigstore OIDC + SPDX SBOM + offline air-gap bundle).
   - `ghcr.io/alphaonedev/ai-memory-pg19:<ver>` — PostgreSQL 19.0 + pinned Apache AGE 1.7.0 (`c6b043d` + `06ce678d`) + pgvector 1.0.0, non-root, CloudNativePG-compatible, `dynamic_shared_memory_type=mmap` (zero `/dev/shm`), `hostssl` healthcheck.
2. **2 Zero-Clone Turnkey Compose Stacks (`compose/`)**:
   - `singleton-cluster` (SQLite + WAL, 60-second bootstrap, `--profile full`, Batman Mode Forms 1–7, 0 GPU).
   - `enterprise-fed` (PG 19 + `asi-hard` 32/32, Batman Mode Forms 1–7, mTLS, RO runtime leaf certs, 4-role separation, `doctor 25/25`, 0 GPU).
3. **1 Hardened Dual-OS Ansible Role (`metal/ansible/`)**:
   - **Ubuntu 24.04 LTS (AppArmor Enforcing)** + **RHEL 9 / Rocky 9 LTS & Fedora (SELinux Enforcing)** — runs identically on bare-metal datacenters (MaaS) and any vanilla AWS, GCP, Azure, or DigitalOcean Linux VM.
4. **1 Clean Enterprise Helm Chart (`helm/ai-memory/`, post-`v1.1.0` GA)**:
   - K8s `PSS restricted` + OpenShift `restricted-v2`, opt-in SPO AppArmor/SELinux, CloudNativePG parity, KMS/Kyverno hooks, and `v1.2.0` Confidential Enclave (`SEV-SNP`/`TDX`/`Kata-CC`) alignment.

## Top-5 Global End-User-Base Cap (Anti-Sprawl Governance)

`ai-memory-cloud` caps support strictly to the **5 largest Linux deployment frameworks by global organization, government, and developer end-user base** (hard ceiling: never >10 surfaces):
1. **Docker / OCI Distroless + Docker Compose**
2. **Podman (Rootless OCI + SELinux)**
3. **Kubernetes + Helm (EKS / GKE / AKS / OpenShift)**
4. **Ubuntu 24.04 LTS (AppArmor) + RHEL 9 / Rocky 9 LTS (SELinux)**
5. **Ansible (Bare-Metal MaaS + any Cloud Linux VM)**

Any future net addition requires proven end-user base mass and triggers a mandatory **net subtraction or net replacement** review — zero mission creep, zero unmaintained sprawl.

## License

Apache License 2.0 — Copyright 2026 AlphaOne LLC.
