<!--
Copyright 2026 AlphaOne LLC
SPDX-License-Identifier: Apache-2.0
-->

# Stage 3 / Stage 4 Live Kubernetes (`PSS: restricted`), Helm & Top-5 Terraform Verification Evidence

This document records the sanitized, reproducible live cloud verification of `terraform/digitalocean/`, all Top-5 Terraform modules (`digitalocean`, `aws`, `gcp`, `azure`, `bare-metal`), and `k8s/helm/ai-memory/` across BOTH Global Configuration Types (`values-singleton.yaml` AND `values-enterprise-fed.yaml`) on an ephemeral **DigitalOcean Kubernetes (DOKS)** cluster with guaranteed **`$0.00/hr` teardown**.

> **Sanitization notice:** All ephemeral public IPv4 addresses, kubeconfig credentials, API keys, TLS private keys, Ed25519 operator private keys, and PostgreSQL DSNs/passwords are excluded from this record. All ephemeral cloud infrastructure was destroyed via `terraform destroy -auto-approve` plus out-of-band `doctl` verification asserting `0` clusters, `0` droplets, `0` load balancers, `0` volumes, and `0` firewalls (`$0.00/hr`).

---

## 1. Verified Immutable Release Digests (`digests/v1.0.5.env`)

| Artifact | Immutable OCI Reference |
| --- | --- |
| `ai-memory` `v1.0.5` | `ghcr.io/alphaonedev/ai-memory@sha256:8ab75d36efd168185d1dca04b18b2b7a2e3442e558808af5ac70bf6632557e80` |
| `pg19-age17-pgvec10` (`PG 19.0 + AGE 1.7.0 + pgvector 1.0.0`) | `ghcr.io/alphaonedev/pg19-age17-pgvec10@sha256:cea6f74ab0ba0d24c62464369fc6f56d36bd4e5278da9633528ff85f002160e0` |

---

## 2. Step A — Top-5 Terraform Validation & Live DOKS Provisioning (`terraform/digitalocean/`)

### Offline Validation Across All Top-5 Cloud Modules (`Terraform v1.14.9`)
All 5 capped Terraform modules initialized and validated cleanly (`terraform init -backend=false && terraform validate` + `terraform fmt -check -recursive`):
- `terraform/digitalocean` (`digitalocean/digitalocean v2.115.0`): `Success! The configuration is valid.`
- `terraform/aws` (`hashicorp/aws v5.100.0`): `Success! The configuration is valid.`
- `terraform/gcp` (`hashicorp/google v6.50.0`): `Success! The configuration is valid.`
- `terraform/azure` (`hashicorp/azurerm v4.81.0`): `Success! The configuration is valid.`
- `terraform/bare-metal` (`hashicorp/local v2.9.1`): `Success! The configuration is valid.`

### Live Ephemeral DOKS Provisioning (`terraform apply`)
- **Module & Flags:** `terraform/digitalocean/` with `environment=s4`, `name_prefix=aimem`, `region=nyc3`, `vpc_ip_range=10.44.0.0/20`, `enable_droplets=false`, `enable_doks=true`, `doks_version=1.36.6-do.4`, `doks_node_size=s-2vcpu-4gb-intel`, `doks_node_count=2`, `ephemeral_test=true`, `ttl_hours=2`.
- **Plan / Apply Result:** `Apply complete! Resources: 2 added, 0 changed, 0 destroyed.` (`digitalocean_vpc.this` + `digitalocean_kubernetes_cluster.doks[0]`, tagged `ai-memory-ephemeral`, `ttl-hours-2`, `destroy_all_associated_resources = true`).
- **Provisioning Duration:** `425.2s` (~7.1 min).
- **Live Cluster & Node Facts (`kubectl get nodes -o wide` / `kubectl version`):**
  - **Kubernetes Server Version:** `v1.36.6` (`1.36.6-do.4`)
  - **Worker Nodes (2× Ready):** `aimem-cpu-pool-32usoh`, `aimem-cpu-pool-32usok`
  - **Node OS / Kernel / CRI:** `Debian GNU/Linux 13 (trixie)`, Linux `6.12.122+deb13-amd64 (amd64)`, `containerd://2.3.6`
  - **Default CSI StorageClass:** `do-block-storage` (`dobs.csi.digitalocean.com`, `ReclaimPolicy: Delete`)

---

## 3. Step B — Live Kubernetes `PSS: restricted` Helm Proof (`singleton-cluster`)

### Namespace & Pod Security Posture
- **Namespace:** `aimem-singleton`
- **PodSecurity Admission Labels (Enforcing):**
  ```yaml
  pod-security.kubernetes.io/enforce: restricted
  pod-security.kubernetes.io/audit: restricted
  pod-security.kubernetes.io/warn: restricted
  ```
- **Helm Lint & Install:** `helm lint --strict k8s/helm/ai-memory -f values-singleton.yaml` (`0 chart(s) failed`) + `helm upgrade --install aimem-singleton ... --wait`.
- **Live Workload Status:**
  - `deployment.apps/aimem-singleton-ai-memory`: `1/1 Ready`, `0` restarts (`aimem-singleton-ai-memory-7688ffc9b-x49wx` `Running` on `aimem-cpu-pool-32usok`).
  - `pvc/aimem-singleton-ai-memory-data`: `Bound` (`RWO`, `do-block-storage`).
  - `NetworkPolicy`: `aimem-singleton-ai-memory-default-deny` + `aimem-singleton-ai-memory-server-allow` active.
- **Verified Live Pod & Container SecurityContext:**
  - `automountServiceAccountToken: false`
  - `podSecurityContext`: `runAsNonRoot: true`, `runAsUser: 65532`, `runAsGroup: 0`, `fsGroup: 0`, `seccompProfile.type: RuntimeDefault`
  - `containerSecurityContext`: `runAsNonRoot: true`, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`
  - **Zero `tmpfs` / zero `/tmp` / zero `/dev/shm`:** Verified `volumeMounts = ["/data", "/data/scratch", "/etc/ai-memory/config", "/keys/runtime"]`, zero `emptyDir.medium: Memory`. Operator CA private key (`ca.key`) and Ed25519 signing private key (`operator.key`) never entered cluster Secrets.

### Live Data-Plane & Fail-Closed Probes (`singleton-cluster`)
- **HTTPS Health Probe (`GET /api/v1/health` with `--cacert ca.crt` + `X-API-Key`):**
  ```json
  {"checks":{"connection":"ok","fts_index":"reachable"},"embedder_ready":false,"federation_enabled":false,"fts_integrity":{"status":"ok"},"service":"ai-memory","status":"ok","version":"1.0.5"}
  ```
  - HTTP `200 OK` (air-gapped `HF_HUB_OFFLINE=1` mode booted cleanly in `<50ms` under default-deny `NetworkPolicy`).
- **Fail-Closed Unattested Write Probe (`POST /api/v1/memories`):**
  ```text
  {"code":"ATTESTATION_FAILED","error":"attestation failed"}
  HTTP_STATUS:403
  ```
- **Attested Write & Recall Proof (`kubectl exec` + HTTPS API):**
  - Stored decision memory (`--scope collective --kind decision`): `id="294800de-c60f-4e1a-94bb-c6aaba1b1459"`, `cid="b3:cd60f72c3e713e42..."`, `fsync="per-commit"`.
  - `GET /api/v1/memories?namespace=stage4-singleton-live`: HTTP `200`, `count=1` matching CID.
  - `POST /api/v1/recall` & CLI `ai-memory --json recall`: HTTP `200`, `count=1`, `mode="keyword"`.

---

## 4. Step C — Live Kubernetes `PSS: restricted` Helm Proof (`enterprise-fed` + PG 19 StatefulSet)

### Namespace & Multi-Replica HA + PG 19 Posture
- **Namespace:** `aimem-fed` with `pod-security.kubernetes.io/enforce=restricted`, `audit=restricted`, `warn=restricted`.
- **Helm Lint & Install:** `helm lint --strict k8s/helm/ai-memory -f values-enterprise-fed.yaml` (`0 chart(s) failed`) + `helm upgrade --install aimem-fed ... --wait`.
- **Live Workload Status:**
  - `statefulset.apps/aimem-fed-ai-memory-pg19`: `1/1 Ready`, `0` restarts (`aimem-fed-ai-memory-pg19-0` `Running`, `pvc/pgdata-aimem-fed-ai-memory-pg19-0` `Bound` on `do-block-storage`).
  - `deployment.apps/aimem-fed-ai-memory`: `2/2 Ready`, `0` restarts across BOTH DOKS nodes (`aimem-cpu-pool-32usok` & `aimem-cpu-pool-32usoh`).
  - `PodDisruptionBudget`: `aimem-fed-ai-memory` (`MIN AVAILABLE=1`, `ALLOWED DISRUPTIONS=1`).
  - `NetworkPolicy`: `default-deny`, `server-allow`, and `pg19-allow` (strictly scoping TCP `:5432` to `ai-memory` and `curator` pods; zero external exposure).
- **Verified Live SecurityContexts (`PSS: restricted` for BOTH `pg19` & `ai-memory`):**
  - `pg19` (`init-pg19` + `pg19`): `runAsNonRoot: true`, `runAsUser: 999`, `runAsGroup: 0`, `fsGroup: 0`, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`, `seccompProfile.type: RuntimeDefault`, `automountServiceAccountToken: false`, zero `/dev/shm` or `emptyDir.medium: Memory`.
  - `ai-memory` (2 replicas): `runAsNonRoot: true`, `runAsUser: 65532`, `runAsGroup: 0`, `fsGroup: 0`, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`, `seccompProfile.type: RuntimeDefault`, `automountServiceAccountToken: false`.

### Live PG 19 + AGE 1.7.0 + pgvector 1.0.0 + `asi-hard` + mTLS Verification
- **Live PostgreSQL 19 Query (`kubectl exec aimem-fed-ai-memory-pg19-0 -- psql ...`):**
  ```text
  mmap|on|TLSv1.3|PostgreSQL 19.0 (Debian 19.0-2.pgdg13+1) on x86_64-pc-linux-gnu, compiled by gcc (Debian 14.2.0-19) 14.2.0, 64-bit
  age=1.7.0
  vector=1.0.0
  ```
- **Live `ai-memory` Boot Logs (Redacted):**
  ```text
  INFO security.posture: asi-hard: pinned security knob knob="AI_MEMORY_MTLS_AGENT_BINDING" effective="enforce" action=AlreadyCompliant
  INFO security.posture: asi-hard: pinned security knob knob="AI_MEMORY_FED_CERT_PEER_BINDING" effective="enforce" action=AlreadyCompliant
  WARN security.posture: asi-hard security posture ENGAGED — fail-closed knobs pinned, loosening refused pinned=41
  INFO security.deployment_shape: deployment shape assessed (#3700) declared="federated" observed_floor="federated" undeclared_promotion=false posture=asi-hard origin="shape_floor"
  INFO ai_memory::daemon_runtime::store_factory: Wave-3 (issue #877): opening Postgres SAL store at postgresql://aimem-fed-ai-memory-pg19.aimem-fed.svc.cluster.local:5432/ai_memory (statement_timeout=30s, embedding_dim=384, auto_migrate=on, pool_max=32, pool_min=2, acquire_timeout=30s)
  INFO store::postgres: Postgres KG backend: AGE kg_backend=age
  INFO ai_memory::daemon_runtime::serve: mTLS enabled — client certs required. Allowlist: /keys/runtime/allowlist.txt
  INFO identity::mtls_agent_binding: mTLS certificate-to-agent binding active (#8357); posture: enforce bound_fingerprints=1
  INFO ai_memory::daemon_runtime::serve: ai-memory listening on https://0.0.0.0:9077
  INFO ai_memory::daemon_runtime::serve: mTLS cert↔x-peer-id binding active (#2045 L6); posture: Enforce bound_fingerprints=1
  ```
- **Fail-Closed Negative mTLS Handshake Proof (Missing Client Cert):**
  ```text
  rc=56
  curl: (56) OpenSSL SSL_read: OpenSSL/3.6.2: error:0A00045C:SSL routines::tlsv13 alert certificate required, errno 0
  ```
- **Authenticated mTLS Probes (`--cacert ca.crt --cert client.crt --key client.key` + `X-API-Key`):**
  - `GET /api/v1/health`: HTTP `200 OK`, `{"checks":{"connection":"ok","fts_index":"not_applicable"},"service":"ai-memory","status":"ok","version":"1.0.5"}`.
  - `GET /api/v1/memories?namespace=stage4-fed`: HTTP `200 OK`, `{"count":0,"memories":[]}`.

---

## 5. Real Live Cloud & Kubernetes Defects Found & Fixed

Every fix below was discovered via live DOKS execution and re-verified green before teardown:

1. **Stale DOKS Kubernetes Version & Forced Droplets in `terraform/digitalocean/`:**
   - Default `doks_version` (`1.31.1-do.4`) was retired by DigitalOcean; updated to supported `1.36.6-do.4`.
   - Added `enable_droplets` (default `true` for full backward compatibility) so DOKS-only deployments (`enable_droplets = false`, `enable_doks = true`) provision zero idle standalone Droplets/volumes while keeping `precondition` fail-closed guards for SSH keys/CIDRs whenever `enable_droplets = true`.
   - Wired `destroy_all_associated_resources = var.ephemeral_test` on `digitalocean_kubernetes_cluster.doks` and added `doks_cluster_name` output.
2. **Invalid `ai-memory serve` Flags, Missing `workingDir`, & `AI_MEMORY_STORE_URL` (`deployment.yaml`, `deployment-curator.yaml`):**
   - Removed unsupported `--profile` and `--posture` flags from `serve`, added `--tls-cert`, `--tls-key`, `--mtls-allowlist` (when `requireClientCert=true`), `--shutdown-grace-secs`, and `workingDir: /data`.
   - For `enterprise-fed`, overrode `command` to shell-less `["/usr/bin/env", "-u", "AI_MEMORY_DB", "/usr/local/bin/ai-memory"]` and wired `AI_MEMORY_STORE_URL` so the image-baked `AI_MEMORY_DB=/data/ai-memory.db` does not shadow PostgreSQL 19.
3. **Read-Only `config.toml` Mount + Writable `AI_MEMORY_KEY_DIR` (`configmap.yaml`, `deployment.yaml`, `values.yaml`):**
   - Mounted `config.toml` read-only from `secrets.apiKeySecretRef` at `/etc/ai-memory/config/ai-memory/config.toml` (`XDG_CONFIG_HOME=/etc/ai-memory/config`) and added disk-backed `scratch` `emptyDir` at `/data/scratch`.
   - Caught live `#3354` boot refusal (`creating key directory /etc/ai-memory/config/ai-memory/keys: Read-only file system (os error 30)`) and pinned `AI_MEMORY_KEY_DIR: "/data/keys"` so Ed25519 ledger signing keys persist on writable `/data/keys` while `config.toml` stays strictly read-only.
4. **Air-Gap `NetworkPolicy` vs HuggingFace Startup-Probe Deadlock (`configmap.yaml`, `values.yaml`):**
   - Under default-deny `NetworkPolicy` (`air-gapped-internal`), `ai-memory` waited ~180s for HuggingFace Hub TCP connect timeout before falling back to keyword mode — exceeding the original 125s startupProbe window and causing restart loops.
   - Pinned `HF_HOME: "/data/cache/huggingface"`, set `HF_HUB_OFFLINE: "1"` when `threeRole.egressMode == "air-gapped-internal"` (cutting air-gap boot time from `180s` to `<50ms`), and raised default `probes.startup.failureThreshold` to `40` (`200s`) for cold non-air-gap model downloads.
5. **PG 19 StatefulSet UID/GID, TLS Key Permissions, Empty-PVC `initdb`, & Clean `pg_isready` (`statefulset-pg19.yaml`, `values.yaml`):**
   - Aligned `pg19.podSecurityContext` to `runAsUser: 999`, `runAsGroup: 0`, `fsGroup: 0` (matching Debian PG 19 UID `999` while allowing read access to `root:root 0440` Kubernetes TLS Secret keys under PostgreSQL `be-secure-openssl.c` rules and OpenShift `restricted-v2`).
   - Added a hardened `PSS: restricted` `init-pg19` `initContainer` (same pinned `@sha256:` image, `readOnlyRootFilesystem: true`, `cap_drop: ALL`) to run `initdb`, enforce `hostssl ... scram-sha-256` `pg_hba.conf`, and install `age` + `vector` extensions on fresh PVCs while keeping the main `pg19` container on direct `/usr/lib/postgresql/19/bin/postgres`.
   - Added `-d <database>` to `pg_isready` readiness/liveness probes, eliminating `FATAL: database "aimem_admin" does not exist` probe log noise.
6. **`enterprise-fed` `asi-hard` Knobs (`configmap.yaml`):**
   - Wired `AI_MEMORY_REQUIRE_API_KEY=1`, `AI_MEMORY_REQUIRE_TLS=1`, `AI_MEMORY_FED_PEER_ATTESTATION={}`, `AI_MEMORY_MTLS_AGENT_BINDING=enforce` + `AI_MEMORY_MTLS_AGENT_BINDING_MAP`, `AI_MEMORY_FED_CERT_PEER_BINDING=enforce` + `AI_MEMORY_FED_CERT_PEER_BINDING_MAP`, and `AI_MEMORY_TLS_CLIENT_ALLOWLIST`.

---

## 6. Budget & Guaranteed `$0.00/hr` Teardown Proof (Gate 7)

- **Cloud Provider & Sizing:** DigitalOcean `nyc3`, `2× s-2vcpu-4gb-intel` (`$0.04167/hr` per node = `$0.0833/hr` total) + two temporary 5–10 GiB CSI volumes (`~$0.002/hr`), zero NAT Gateways.
- **Total Live Cluster Runtime & Spend:** `~23 minutes` total -> **`~$0.04 USD`** (well below the `$5.00` sprint cap).
- **Verified Post-Teardown Out-of-Band `doctl` Counts:**
  ```text
  doctl kubernetes cluster list --no-header | wc -l      == 0
  doctl compute droplet list --no-header | wc -l         == 0
  doctl compute load-balancer list --no-header | wc -l   == 0
  doctl compute volume list --no-header | wc -l          == 0
  doctl compute firewall list --no-header | wc -l        == 0
  ```
  **Status:** `$0.00/hr` verified.
