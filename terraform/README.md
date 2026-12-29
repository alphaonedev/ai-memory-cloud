<!--
Copyright 2026 AlphaOne LLC
SPDX-License-Identifier: Apache-2.0
-->

# Top-5 Production Cloud Terraform / OpenTofu Modules (`terraform/`)

Strictly governed by the **Top-5 Global End-User-Base Cap** ([`alphaonedev/ai-memory-mcp#10854`](https://github.com/alphaonedev/ai-memory-mcp/issues/10854)) — zero niche provider sprawl, 100% compatible with **Terraform `>= 1.6`** and **OpenTofu `>= 1.6`**.

| # | Module | Target Environment | Provisioned Primitives |
|---|---|---|---|
| 1 | [`digitalocean/`](./digitalocean/) | DigitalOcean Droplets + VPC + Firewall (+ optional DOKS / Managed PG) | Private VPC, strict Firewall (`:9077` scoped, `:5432` VPC-only), encrypted NVMe block volume, zero-GPU Droplets, optional DOKS |
| 2 | [`aws/`](./aws/) | AWS VPC + EC2/ASG + EKS-ready SGs + KMS + EBS `gp3` | Private VPC/subnets, customer-managed KMS key (auto-rotated), IMDSv2-required Launch Template/ASG, encrypted `gp3` (`3,000–16,000` IOPS), EKS-ready tags |
| 3 | [`gcp/`](./gcp/) | GCP VPC + Shielded GCE + GKE-ready ranges + Cloud KMS + PD-SSD/Hyperdisk | Custom VPC + Private Google Access, optional GKE pod/service secondary ranges, Shielded VM (`secure_boot`, `vtpm`), Cloud KMS CMEK, PD-SSD / Hyperdisk |
| 4 | [`azure/`](./azure/) | Azure VNet + NSG + Linux VM + AKS-ready subnet + Premium SSD v2 + Key Vault | Isolated VNet + optional AKS subnet, deny-default NSG, RBAC Key Vault (purge-protected), Premium SSD v2 (`3,000–16,000` IOPS), SSH-key-only Linux VM |
| 5 | [`bare-metal/`](./bare-metal/) | Bare-Metal Datacenter MaaS / Libvirt / Generic SSH Handoff | Validates dual-OS fleet (`ubuntu_2404_nodes` AppArmor + `rhel9_rocky9_fedora_nodes` SELinux) and emits ready-to-run `metal/ansible` inventory, group vars, and zero-`/tmp` cloud-init |

## Recommended 0-GPU Sizing Defaults

`ai-memory` requires **0 GPUs** on the memory host (embeddings run on local CPU or external/internal OpenAI-compatible inference endpoints under Topologies T1–T4).

| Tier / Mode | vCPU | RAM | GPU | Storage & NVMe IOPS | Network Bandwidth |
|---|---|---|---|---|---|
| **Small / `singleton-cluster`** (SQLite + WAL) | 2–4 vCPU | 4–8 GiB | **0 GPU** | 50–100 GiB encrypted NVMe (`3,000` IOPS, `125 MB/s`) | 1–2 Gbps private VPC |
| **Production / `enterprise-fed`** (PG 19 + AGE 1.7 + pgvector 1.0) | 4–8 vCPU (app) + 4–8 vCPU (PG 19) | 8–16 GiB (app) + 16–32 GiB (PG 19) | **0 GPU** | 100–500 GiB encrypted NVMe (`6,000–10,000` IOPS, `250–500 MB/s`) | 5–10 Gbps private VPC |
| **High-Scale / Federation** (Multi-replica + CNPG/Dedicated PG 19) | 8–16 vCPU (app) + 16+ vCPU (PG 19) | 16–32 GiB (app) + 64+ GiB (PG 19) | **0 GPU** | 500 GiB–2 TiB encrypted NVMe (`12,000–16,000` IOPS, `750–1,000 MB/s`) | 10–25 Gbps private VPC |

## Security & Out-of-Band `$0.00/hr` Ephemeral Teardown Hygiene

- **Zero Hardcoded Credentials:** Every module consumes cloud credentials strictly through environment variables, OIDC workload identity, or operator-supplied KMS/Vault references — never committed `.tfvars` or inline secrets.
- **Zero `/tmp`, `/var/tmp`, `/dev/shm`, or `tmpfs`:** Cloud-init bootstrap scripts store disk-backed scratch under `/var/lib/ai-memory/scratch` and mount dedicated block volumes with `nodev,nosuid,noexec`.
- **Ephemeral Smoke Burst Hygiene (Gate 7):**
  - Set `ephemeral_test = true` and `ttl_hours = 2` (hard max `2` hours) to stamp every cloud resource with the mandatory `ai-memory-ephemeral` tag/label for out-of-band cloud janitor reaping.
  - **Never** enable NAT Gateways during ephemeral test runs (`enable_nat_gateway = false` by default in `aws/`).
  - Always run `terraform destroy -auto-approve` immediately after verification and confirm `$0.00/hr` surviving spend (`<= $25.00` hard cap per campaign).

## Validation Commands

```bash
# Format check across all 5 modules
terraform fmt -check -recursive terraform/

# Validate each module offline (backend disabled)
for mod in digitalocean aws gcp azure bare-metal; do
  (cd "terraform/${mod}" && terraform init -backend=false && terraform validate)
done
```
