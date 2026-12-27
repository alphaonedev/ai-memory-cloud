<!--
Copyright 2026 AlphaOne LLC
SPDX-License-Identifier: Apache-2.0
-->

# Container PaaS Quickstart (`ai-memory` OCI on Managed Container Platforms)

Run the exact same signed multi-arch `ghcr.io/alphaonedev/ai-memory` OCI image across **AWS ECS Fargate**, **Google Cloud Run**, **Azure Container Apps**, and **DigitalOcean App Platform** with **0 GPU required** and zero extra IaC sprawl.

> **Critical PostgreSQL 19 + Apache AGE 1.7 Note (`enterprise-fed`):**
> Managed cloud PostgreSQL services (**AWS RDS**, **Google Cloud SQL**, **Azure Database for PostgreSQL**, and **DigitalOcean Managed Databases**) do **not** currently bundle **Apache AGE 1.7.0 on PostgreSQL 19**.
> - For **`enterprise-fed`**, deploy our non-root, CloudNativePG-compatible **`ghcr.io/alphaonedev/ai-memory-pg19`** image (on ECS/Compute/K8s) OR provision a hardened PG 19 + AGE 1.7 + pgvector 1.0 Linux VM using [`metal/ansible/`](../metal/ansible/README.md) over private VPC `hostssl` (`sslmode=verify-full`).
> - For **`singleton-cluster`** (SQLite + WAL), attach a **single-writer `ReadWriteOnce` block volume** (`replicas: 1`, `AI_MEMORY_DB_SYNCHRONOUS=FULL`). Never run SQLite WAL across multiple replicas, NFS/EFS/SMB, or ephemeral scale-to-zero containers.

---

## Universal Container Security Contract (All 4 PaaS Targets)

Pin every deployment by immutable `@sha256:` digest from [`digests/v1.0.4.env`](../digests/v1.0.4.env) (bumping to `v1.0.5` upon release):

| Setting | Required Value | Why (Audit Locks #1–#9) |
|---|---|---|
| **Image** | `${REGISTRY_PREFIX}/alphaonedev/ai-memory@${AI_MEMORY_DIGEST}` | Immutable supply-chain pin; supports air-gap mirrors. |
| **User / FS** | `65532:0`, `readOnlyRootFilesystem: true`, `cap_drop: [ALL]` | Numeric non-root + OpenShift `2770` setgid parity. |
| **Port / Stop** | TCP `9077` (TLS/mTLS), `SIGTERM` with `90s` drain timeout | Graceful WAL / PG connection drain (`STOPSIGNAL SIGTERM`). |
| **Scratch / Cache** | `TMPDIR=/data/scratch`, `AI_MEMORY_EMBEDDER_CACHE=/data/cache` | Zero `/tmp`, `/var/tmp`, or `/dev/shm` usage. |
| **Secrets** | Inject `AI_MEMORY_API_KEY` (`>=32` chars) + RO leaf certs via cloud KMS/Secret Manager | Fail-closed boot; never bake keys or mount CA private keys. |
| **GPU** | `0` (`NONE`) | 3-role AI/LLM/embedding wiring runs 100% on CPU/HTTPS. |

> **Honest FIPS 140-3 Disclosure:** `v1.0.4` and `v1.0.5` images use non-FIPS `ring`/Debian 12 (`FIPS_DISCLOSURE=non-fips-ring-debian12`). Do not claim FedRAMP SC-13 / FIPS 140-3 until the post-`v1.2.4` `aws-lc-fips` + UBI 9 add-on ships.

---

## 1. AWS ECS Fargate (Mid-Market & High-Scale `enterprise-fed`)

- **Task sizing:** `1 vCPU / 2 GB RAM` (minimum `0.5 vCPU / 1 GB`), `linux/arm64` (Graviton) or `linux/amd64`, **0 GPU**.
- **Security:** `readonlyRootFilesystem: true`, `user: "65532:0"`, `linuxParameters.capabilities.drop: ["ALL"]`, `stopTimeout: 90`.
- **Secrets:** Pull `AI_MEMORY_API_KEY` and `AI_MEMORY_PG_URL` (`sslmode=verify-full`) from **AWS Secrets Manager** (`valueFrom`), never plaintext task env.
- **Database tier:** Run `ai-memory-pg19` on an EBS-backed private subnet EC2/ECS node (provisioned via [`metal/ansible/`](../metal/ansible/README.md)) in the same AZ placement group; lock Security Group `:5432` strictly to the ECS task SG.

## 2. Google Cloud Run (Stateless `enterprise-fed` HTTP/MCP Frontends)

- **Service shape:** `--cpu=1 --memory=2Gi --port=9077 --min-instances=1` (keep `min-instances >= 1` to avoid cold-start latency for active agent swarms; **never** run SQLite `singleton-cluster` on stateless Cloud Run).
- **Secrets & VPC:** Mount `AI_MEMORY_API_KEY` and leaf TLS certs from **Secret Manager** as read-only volumes (`/keys/runtime:ro`); route outbound PG `:5432` traffic over **Direct VPC Egress** to a private GCE `ai-memory-pg19` host (not Cloud SQL).
- **Custom CA / Air-Gap:** Set `SSL_CERT_FILE=/keys/runtime/ca.crt` and mirror the image into **Artifact Registry** (`REGISTRY_PREFIX=<region>-docker.pkg.dev/<project>/<repo>`).

## 3. Azure Container Apps (Managed Envoy TLS + Private VNet `enterprise-fed`)

- **Container spec:** `1.0 vCPU / 2.0 GiB`, ingress TCP/HTTPS on `9077`, `terminationGracePeriodSeconds: 90`, `allowInsecure: false`.
- **Secrets:** Bind **Azure Key Vault** managed-identity references to `AI_MEMORY_API_KEY` and `AI_MEMORY_PG_URL` (`sslmode=verify-full`).
- **Database tier:** Deploy `ai-memory-pg19` on an encrypted Premium SSD Linux VM (Ubuntu 24.04 AppArmor or RHEL 9 SELinux via `metal/ansible/`) inside the same private VNet subnet (not Azure Flexible Server).

## 4. DigitalOcean App Platform (Small-Team Quickstart)

- **Best fit:** Stateless `enterprise-fed` frontend (`basic-s` / `professional-xs`, `1–2 vCPU / 2 GB RAM`) connected over **DO VPC** to a hardened `ai-memory-pg19` Droplet (`s-4vcpu-16gb`) configured with [`metal/ansible/`](../metal/ansible/README.md).
- **Single-Node Alternative (`singleton-cluster`):** Because DO App Platform containers have ephemeral local disks, use a single hardened DO Droplet (`s-2vcpu-4gb`) running [`compose/singleton-cluster/`](../compose/singleton-cluster/README.md) with a persistent block volume for SQLite + WAL.

---

## Verification After Deploy

Run the unified 7-gate harness against your live endpoint:

```bash
python3 tests/deploy_verify.py --mode live --target-url https://<your-paas-endpoint>:9077 --profile enterprise-fed
```
