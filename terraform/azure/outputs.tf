# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0

output "resource_group_name" {
  description = "Azure Resource Group name."
  value       = azurerm_resource_group.this.name
}

output "vnet_id" {
  description = "Azure Virtual Network ID."
  value       = azurerm_virtual_network.this.id
}

output "app_subnet_id" {
  description = "Private subnet ID for ai-memory VMs."
  value       = azurerm_subnet.app.id
}

output "aks_subnet_id" {
  description = "Dedicated AKS-ready subnet ID (when enable_aks_subnet = true)."
  value       = length(azurerm_subnet.aks) > 0 ? azurerm_subnet.aks[0].id : null
}

output "nsg_id" {
  description = "Network Security Group ID."
  value       = azurerm_network_security_group.app.id
}

output "key_vault_uri" {
  description = "Azure Key Vault URI (when enable_key_vault = true)."
  value       = length(azurerm_key_vault.this) > 0 ? azurerm_key_vault.this[0].vault_uri : null
}

output "vm_private_ip" {
  description = "Private VNet IPv4 address of the ai-memory Linux VM."
  value       = azurerm_network_interface.app.private_ip_address
}

output "managed_disk_id" {
  description = "Premium SSD v2 managed data disk ID."
  value       = azurerm_managed_disk.data.id
}
