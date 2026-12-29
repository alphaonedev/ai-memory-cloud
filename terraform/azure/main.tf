# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0

locals {
  common_tags = merge(
    {
      Project          = "ai-memory-cloud"
      Environment      = var.environment
      GlobalConfigType = var.global_config_type
      ManagedBy        = "terraform"
    },
    var.ephemeral_test ? {
      EphemeralTag = "ai-memory-ephemeral"
      TTLHours     = tostring(var.ttl_hours)
    } : {}
  )

  # Disk-backed cloud-init bootstrap (ZERO /tmp, /var/tmp, or /dev/shm usage)
  custom_data_b64 = base64encode(<<-EOT
    #cloud-config
    runcmd:
      - install -d -m 2770 /var/lib/ai-memory /var/lib/ai-memory/scratch /var/lib/ai-memory/cache
      - install -d -m 0700 /etc/ai-memory/operator-ca
      - install -d -m 0750 /etc/ai-memory/runtime-certs
  EOT
  )
}

resource "azurerm_resource_group" "this" {
  name     = "${var.name_prefix}-${var.environment}-rg"
  location = var.location
  tags     = local.common_tags
}

resource "azurerm_virtual_network" "this" {
  name                = "${var.name_prefix}-${var.environment}-vnet"
  location            = azurerm_resource_group.this.location
  resource_group_name = azurerm_resource_group.this.name
  address_space       = [var.vnet_address_space]
  tags                = local.common_tags
}

resource "azurerm_subnet" "app" {
  name                 = "${var.name_prefix}-${var.environment}-app-subnet"
  resource_group_name  = azurerm_resource_group.this.name
  virtual_network_name = azurerm_virtual_network.this.name
  address_prefixes     = [var.app_subnet_cidr]
}

resource "azurerm_subnet" "aks" {
  count                = var.enable_aks_subnet ? 1 : 0
  name                 = "${var.name_prefix}-${var.environment}-aks-subnet"
  resource_group_name  = azurerm_resource_group.this.name
  virtual_network_name = azurerm_virtual_network.this.name
  address_prefixes     = [var.aks_subnet_cidr]
}

resource "azurerm_network_security_group" "app" {
  name                = "${var.name_prefix}-${var.environment}-nsg"
  location            = azurerm_resource_group.this.location
  resource_group_name = azurerm_resource_group.this.name
  tags                = local.common_tags

  security_rule {
    name                       = "AllowAiMemoryMtls"
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "9077"
    source_address_prefixes    = var.api_allowed_cidrs
    destination_address_prefix = var.app_subnet_cidr
  }

  security_rule {
    name                       = "AllowPg19VnetInternal"
    priority                   = 110
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "5432"
    source_address_prefix      = var.vnet_address_space
    destination_address_prefix = var.app_subnet_cidr
  }

  security_rule {
    name                       = "DenyAllOtherInbound"
    priority                   = 4096
    direction                  = "Inbound"
    access                     = "Deny"
    protocol                   = "*"
    source_port_range          = "*"
    destination_port_range     = "*"
    source_address_prefix      = "*"
    destination_address_prefix = "*"
  }
}

resource "azurerm_subnet_network_security_group_association" "app" {
  subnet_id                 = azurerm_subnet.app.id
  network_security_group_id = azurerm_network_security_group.app.id
}

resource "azurerm_key_vault" "this" {
  count                      = var.enable_key_vault ? 1 : 0
  name                       = "${var.name_prefix}-${var.environment}-${var.key_vault_name_suffix}"
  location                   = azurerm_resource_group.this.location
  resource_group_name        = azurerm_resource_group.this.name
  tenant_id                  = var.tenant_id
  sku_name                   = "standard"
  rbac_authorization_enabled = true
  purge_protection_enabled   = true
  soft_delete_retention_days = 90
  tags                       = local.common_tags

  network_acls {
    default_action = "Deny"
    bypass         = "AzureServices"
  }
}

resource "azurerm_managed_disk" "data" {
  name                 = "${var.name_prefix}-${var.environment}-data-pv2"
  location             = azurerm_resource_group.this.location
  resource_group_name  = azurerm_resource_group.this.name
  storage_account_type = "PremiumV2_LRS"
  create_option        = "Empty"
  disk_size_gb         = var.data_disk_size_gb
  disk_iops_read_write = var.data_disk_iops
  disk_mbps_read_write = var.data_disk_mbps
  zone                 = var.availability_zone
  tags                 = local.common_tags
}

resource "azurerm_network_interface" "app" {
  name                = "${var.name_prefix}-${var.environment}-nic-01"
  location            = azurerm_resource_group.this.location
  resource_group_name = azurerm_resource_group.this.name
  tags                = local.common_tags

  ip_configuration {
    name                          = "internal"
    subnet_id                     = azurerm_subnet.app.id
    private_ip_address_allocation = "Dynamic"
  }
}

resource "azurerm_linux_virtual_machine" "app" {
  name                            = "${var.name_prefix}-${var.environment}-vm-01"
  resource_group_name             = azurerm_resource_group.this.name
  location                        = azurerm_resource_group.this.location
  size                            = var.vm_size
  zone                            = var.availability_zone
  admin_username                  = var.admin_username
  disable_password_authentication = true
  network_interface_ids           = [azurerm_network_interface.app.id]
  custom_data                     = local.custom_data_b64
  tags                            = local.common_tags

  admin_ssh_key {
    username   = var.admin_username
    public_key = var.ssh_public_key
  }

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "Premium_LRS"
  }

  source_image_reference {
    publisher = "Canonical"
    offer     = "ubuntu-24_04-lts"
    sku       = "server"
    version   = var.vm_image_version
  }
}

resource "azurerm_virtual_machine_data_disk_attachment" "data" {
  managed_disk_id    = azurerm_managed_disk.data.id
  virtual_machine_id = azurerm_linux_virtual_machine.app.id
  lun                = 0
  caching            = "None"
}
