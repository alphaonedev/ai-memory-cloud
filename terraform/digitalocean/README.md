<!--
Copyright 2026 AlphaOne LLC
SPDX-License-Identifier: Apache-2.0
-->

# DigitalOcean Terraform / OpenTofu Module (`terraform/digitalocean/`)

Provisions an isolated DigitalOcean VPC, strict cloud Firewall, encrypted NVMe block volumes, 0-GPU Linux Droplets (Ubuntu 24.04 LTS or Rocky 9) ready for `metal/ansible`, optional private PG 19 node (or Managed PG), and an optional DOKS cluster for `k8s/helm/ai-memory`.

## Auth & Usage

Authenticate via `DIGITALOCEAN_TOKEN` (never hardcode tokens in `.tf` or `.tfvars`):

```bash
cd terraform/digitalocean
terraform init
terraform plan \
  -var='ssh_key_fingerprints=["aa:bb:cc:..."]' \
  -var='ssh_allowed_cidrs=["203.0.113.10/32"]'
```

For ephemeral DOKS-only Kubernetes verification (Gate 7, `$0.00/hr` teardown, zero standalone Droplets):

```bash
terraform apply \
  -var='environment=ephemeral' \
  -var='ephemeral_test=true' \
  -var='ttl_hours=2' \
  -var='enable_droplets=false' \
  -var='enable_doks=true' \
  -var='doks_node_size=s-2vcpu-4gb-intel' \
  -var='doks_node_count=2'
# Always destroy immediately after verification:
terraform destroy -auto-approve
```

For ephemeral VM smoke verification (Gate 7, `$0.00/hr` teardown):

```bash
terraform apply \
  -var='environment=ephemeral' \
  -var='ephemeral_test=true' \
  -var='ttl_hours=2' \
  -var='ssh_key_fingerprints=["aa:bb:cc:..."]' \
  -var='ssh_allowed_cidrs=["203.0.113.10/32"]'
# Always destroy immediately after verification:
terraform destroy -auto-approve
```
