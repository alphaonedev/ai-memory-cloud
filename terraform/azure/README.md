<!--
Copyright 2026 AlphaOne LLC
SPDX-License-Identifier: Apache-2.0
-->

# Azure Terraform / OpenTofu Module (`terraform/azure/`)

Provisions an Azure Resource Group, VNet + private VM subnet + optional AKS-ready subnet, deny-default NSG, RBAC + purge-protected Key Vault hook, Premium SSD v2 data disk (`3,000–16,000` IOPS), and a passwordless SSH-key-only Ubuntu 24.04 LTS Linux VM.

Authenticate via Azure OIDC / Managed Identity (`az login` / `ARM_USE_OIDC=true`) — never commit client secrets.

```bash
cd terraform/azure
terraform init
terraform plan \
  -var='tenant_id=<entra-tenant-uuid>' \
  -var='ssh_public_key=ssh-ed25519 AAAA...'
```
