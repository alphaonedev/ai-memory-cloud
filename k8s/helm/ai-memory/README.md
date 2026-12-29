<!--
Copyright 2026 AlphaOne LLC
SPDX-License-Identifier: Apache-2.0
-->

# `ai-memory` Production Kubernetes Helm Chart (`k8s/helm/ai-memory/`)

Enterprise-hardened Helm v3 chart targeting **EKS, GKE, AKS, DOKS, and OpenShift** under the Kubernetes **`restricted` PodSecurity Standard** and **OpenShift `restricted-v2`** SCC.

## Security & Supply-Chain Guarantees

- **Immutable `@sha256:` OCI Digests Only:** Pinned to `v1.0.5` (`ghcr.io/alphaonedev/ai-memory@sha256:8ab75d36...`) and certified PostgreSQL 19 + Apache AGE 1.7 + pgvector 1.0 (`ghcr.io/alphaonedev/pg19-age17-pgvec10@sha256:cea6f74a...`). Zero mutable `:latest` tags.
- **Zero Baked Secrets:** All API keys, PostgreSQL `sslmode=verify-full` DSNs, and runtime leaf TLS certificates are injected via existing Kubernetes `Secret` references provisioned out-of-band (External Secrets Operator, CSI KMS Driver, or SealedSecrets). Operator CA private keys are **never** mounted into runtime pods.
- **Zero `/tmp`, `/var/tmp`, `/dev/shm`, or `tmpfs`:** Every container runs with `readOnlyRootFilesystem: true`, `TMPDIR` pointed at disk-backed volumes (`/data/scratch` or `/var/lib/postgresql/run/scratch`), PG 19 `dynamic_shared_memory_type=mmap`, and disk-backed `emptyDir: {}` (never `medium: Memory`).
- **Hardened Pod/Container Contexts:** `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `capabilities.drop: ["ALL"]`, `seccompProfile.type: RuntimeDefault`, `automountServiceAccountToken: false`, plus opt-in AppArmor (`appArmorProfile`) and SELinux / Security Profiles Operator (`seLinuxOptions`).
- **Default-Deny `NetworkPolicy` + `PodDisruptionBudget`:** Blocks all unallowed ingress/egress by default; PG 19 `:5432` is strictly reachable only from `ai-memory` and `curator` pods.

## Global Configuration Types

| Mode | Values File | Storage & Topology |
|---|---|---|
| `singleton-cluster` | `values-singleton.yaml` | SQLite + WAL (`FULL`), strict `replicaCount: 1`, single-writer RWO PVC, 0-GPU |
| `enterprise-fed` | `values-enterprise-fed.yaml` | PG 19 + AGE 1.7 + pgvector 1.0 (`mmap`, TLSv1.3, `sslmode=verify-full`), `asi-hard`, mTLS, optional CloudNativePG external hook, 0-GPU |

## Quickstart

### 1. Provision Out-of-Band Secrets (ESO / KMS / `kubectl`)

Never place raw secrets inside `values.yaml`. Create or sync:
- `ai-memory-api-key` (keys: `AI_MEMORY_API_KEY` with `>=32` random chars, and `config.toml` declaring top-level `api_key` and `[deployment] shape = "singleton"` or `"federated"`)
- `ai-memory-runtime-tls` (keys: `server.crt`, `server.key`, `ca.crt`, optional `operator-verify.pub`; plus in `enterprise-fed`: `allowlist.txt`, space-separated `mtls-agent-map.txt`, and `mtls-peer-map.txt`)
- For `enterprise-fed`:
  - `ai-memory-pg-credentials` (keys: `AI_MEMORY_PG_URL` with `sslmode=verify-full`, optional `AI_MEMORY_CURATOR_PG_URL`)
  - `ai-memory-pg-admin` (key: `POSTGRES_PASSWORD`, when using built-in PG 19 StatefulSet)
  - `ai-memory-pg-runtime-tls` (keys: `pg-server.crt`, `pg-server.key`, `ca.crt`)

### 2. Install `enterprise-fed` (Default)

```bash
helm upgrade --install ai-memory ./k8s/helm/ai-memory \
  --namespace ai-memory --create-namespace \
  -f ./k8s/helm/ai-memory/values-enterprise-fed.yaml
```

### 3. Install `singleton-cluster`

```bash
helm upgrade --install ai-memory ./k8s/helm/ai-memory \
  --namespace ai-memory --create-namespace \
  -f ./k8s/helm/ai-memory/values-singleton.yaml
```

### 4. OpenShift `restricted-v2`, Air-Gap Mirrors & CloudNativePG

```bash
# OpenShift restricted-v2 (lets SCC allocate UID with group 0):
helm template ai-memory ./k8s/helm/ai-memory \
  -f ./k8s/helm/ai-memory/values-enterprise-fed.yaml \
  --set openshift.enabled=true

# Air-gap private registry + corporate root CA ConfigMap:
helm template ai-memory ./k8s/helm/ai-memory \
  -f ./k8s/helm/ai-memory/values-enterprise-fed.yaml \
  --set global.registryPrefix=registry.corp.internal:5000 \
  --set global.customCaConfigMap=corp-root-ca

# External CloudNativePG (CNPG) cluster instead of built-in PG 19 StatefulSet:
helm template ai-memory ./k8s/helm/ai-memory \
  -f ./k8s/helm/ai-memory/values-enterprise-fed.yaml \
  --set pg19.externalCnpg.enabled=true \
  --set pg19.externalCnpg.clusterName=aimem-pg19 \
  --set pg19.externalCnpg.host=aimem-pg19-rw.ai-memory.svc.cluster.local
```

## Cryptographic Posture Disclosure

`v1.0.5` binaries link non-FIPS `ring`/`rustls` on Debian 12 (`FIPS_DISCLOSURE=non-fips-ring-debian12`). Do not claim FedRAMP SC-13 / FIPS 140-3 compliance until the post-`v1.2.4` `aws-lc-fips` + UBI 9 track.
