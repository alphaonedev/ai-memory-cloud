<!--
Copyright 2026 AlphaOne LLC
SPDX-License-Identifier: Apache-2.0
-->

# Bare-Metal / MaaS / Libvirt Handoff Module (`terraform/bare-metal/`)

Validates bare-metal datacenter (Canonical MaaS, Libvirt/KVM, or generic SSH) node declarations and emits ready-to-run **`metal/ansible`** artifacts:

- `inventory.ini` with Dual-OS groups (`[ubuntu_2404_nodes]` AppArmor Enforcing + `[rhel9_rocky9_fedora_nodes]` SELinux Enforcing)
- `group_vars/ai_memory_fleet.yml` with zero-`/tmp` paths, 3-role 0-GPU T1–T4 topology, and fail-closed zero-secret posture
- `cloud-init-maas.yml` for MaaS / Libvirt provisioning

```bash
cd terraform/bare-metal
terraform init
terraform apply \
  -var='nodes=[{name="rack01-u24",ansible_host="10.10.0.11",ansible_user="ubuntu",os_family="ubuntu2404",mode="enterprise-fed",luks_device="/dev/nvme1n1"}]'
```
