<!--
Copyright 2026 AlphaOne LLC
SPDX-License-Identifier: Apache-2.0
-->

# GCP Terraform / OpenTofu Module (`terraform/gcp/`)

Provisions a custom GCP VPC, Private Google Access subnet with optional GKE secondary Pod/Service ranges, IAP-only SSH + scoped `:9077` + tag-isolated `:5432` firewalls, an auto-rotating Cloud KMS CMEK key, an encrypted `pd-ssd` / `hyperdisk-balanced` data disk, and a private Shielded GCE VM (`secure_boot`, `vtpm`, `integrity_monitoring`, OS Login).

Authenticate via Application Default Credentials / Workload Identity Federation — never commit JSON service account keys.

```bash
cd terraform/gcp
terraform init
terraform plan -var='project_id=my-gcp-project-id'
```
