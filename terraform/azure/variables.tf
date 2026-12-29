# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0

variable "environment" {
  description = "Deployment environment label (e.g., prod, staging, ephemeral)."
  type        = string
  default     = "prod"
}

variable "name_prefix" {
  description = "Prefix applied to Azure resources."
  type        = string
  default     = "aimem"
}

variable "location" {
  description = "Azure region."
  type        = string
  default     = "eastus2"
}

variable "availability_zone" {
  description = "Azure availability zone (required for Premium SSD v2)."
  type        = string
  default     = "1"
}

variable "vnet_address_space" {
  description = "Virtual Network CIDR."
  type        = string
  default     = "10.70.0.0/16"
}

variable "app_subnet_cidr" {
  description = "Private subnet CIDR for ai-memory VMs."
  type        = string
  default     = "10.70.1.0/24"
}

variable "enable_aks_subnet" {
  description = "Provision a dedicated AKS-ready subnet for running k8s/helm/ai-memory on AKS."
  type        = bool
  default     = true
}

variable "aks_subnet_cidr" {
  description = "Dedicated subnet CIDR for AKS nodes when enable_aks_subnet is true."
  type        = string
  default     = "10.70.16.0/20"
}

variable "global_config_type" {
  description = "Global Config Type: enterprise-fed or singleton-cluster."
  type        = string
  default     = "enterprise-fed"

  validation {
    condition     = contains(["singleton-cluster", "enterprise-fed"], var.global_config_type)
    error_message = "global_config_type must be 'singleton-cluster' or 'enterprise-fed'."
  }
}

variable "vm_size" {
  description = "0-GPU Azure Linux VM SKU for ai-memory."
  type        = string
  default     = "Standard_D4s_v5"
}

variable "vm_image_version" {
  description = "Pinned Azure Marketplace Ubuntu 24.04 LTS image version (override with latest certified patch release)."
  type        = string
  default     = "24.04.202501200"
}

variable "admin_username" {
  description = "Linux VM admin username (SSH key-only auth; password auth disabled)."
  type        = string
  default     = "aimemops"
}

variable "ssh_public_key" {
  description = "Operator SSH public key material (never embed private keys)."
  type        = string

  validation {
    condition     = can(regex("^(ssh-ed25519|ssh-rsa|ecdsa-sha2-) ", var.ssh_public_key))
    error_message = "ssh_public_key must be a valid OpenSSH public key string."
  }
}

variable "data_disk_size_gb" {
  description = "Premium SSD v2 data disk size in GiB."
  type        = number
  default     = 100

  validation {
    condition     = var.data_disk_size_gb >= 20 && var.data_disk_size_gb <= 16384
    error_message = "data_disk_size_gb must be between 20 and 16384 GiB."
  }
}

variable "data_disk_iops" {
  description = "Provisioned Premium SSD v2 IOPS (3000-16000)."
  type        = number
  default     = 6000

  validation {
    condition     = var.data_disk_iops >= 3000 && var.data_disk_iops <= 16000
    error_message = "data_disk_iops must be between 3000 and 16000."
  }
}

variable "data_disk_mbps" {
  description = "Provisioned Premium SSD v2 throughput in MB/s (125-1000)."
  type        = number
  default     = 250

  validation {
    condition     = var.data_disk_mbps >= 125 && var.data_disk_mbps <= 1000
    error_message = "data_disk_mbps must be between 125 and 1000 MB/s."
  }
}

variable "enable_key_vault" {
  description = "Provision an RBAC-enforced, purge-protected Azure Key Vault hook for secrets & KMS."
  type        = bool
  default     = true
}

variable "tenant_id" {
  description = "Azure Entra ID tenant UUID (required when enable_key_vault = true)."
  type        = string
  default     = "00000000-0000-0000-0000-000000000000"
}

variable "key_vault_name_suffix" {
  description = "Globally unique alphanumeric suffix for Azure Key Vault (max 8 chars)."
  type        = string
  default     = "kv01"

  validation {
    condition     = can(regex("^[a-z0-9]{2,8}$", var.key_vault_name_suffix))
    error_message = "key_vault_name_suffix must be 2-8 lowercase alphanumeric characters."
  }
}

variable "api_allowed_cidrs" {
  description = "Private CIDRs allowed to reach ai-memory mTLS :9077."
  type        = list(string)
  default     = ["10.70.0.0/16"]
}

variable "ephemeral_test" {
  description = "Tag resources with ai-memory-ephemeral for out-of-band $0.00/hr teardown."
  type        = bool
  default     = false
}

variable "ttl_hours" {
  description = "Out-of-band janitor TTL in hours for ephemeral runs (1-2 hours max)."
  type        = number
  default     = 2

  validation {
    condition     = var.ttl_hours >= 1 && var.ttl_hours <= 2
    error_message = "ttl_hours must be between 1 and 2 hours."
  }
}
