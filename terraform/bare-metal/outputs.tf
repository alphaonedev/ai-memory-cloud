# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0

output "inventory_path" {
  description = "Path to the generated metal/ansible INI inventory file."
  value       = local_file.ansible_inventory.filename
}

output "group_vars_path" {
  description = "Path to the generated AppArmor/SELinux enforcing group_vars YAML file."
  value       = local_file.ansible_group_vars.filename
}

output "maas_cloud_init_path" {
  description = "Path to the generated zero-/tmp MaaS / Libvirt cloud-init file."
  value       = local_file.maas_cloud_init.filename
}

output "ansible_command" {
  description = "Ready-to-run Ansible command (inject secrets via Ansible Vault / KMS; zero baked secrets)."
  value       = "ansible-playbook -i ${local_file.ansible_inventory.filename} metal/ansible/playbooks/site.yml --ask-vault-pass -e @secrets.vault.yml"
}
