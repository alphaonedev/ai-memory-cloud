# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0

variable "project_id" {
  description = "GCP Project ID."
  type        = string

  validation {
    condition     = length(var.project_id) >= 6
    error_message = "project_id must be a valid GCP project identifier."
  }
}

variable "environment" {
  description = "Deployment environment label (e.g., prod, staging, ephemeral)."
  type        = string
  default     = "prod"
}

variable "name_prefix" {
  description = "Prefix applied to GCP resources."
  type        = string
  default     = "ai-memory"
}

variable "region" {
  description = "GCP region."
  type        = string
  default     = "us-central1"
}

variable "zone" {
  description = "GCP zone for GCE instance and persistent disk."
  type        = string
  default     = "us-central1-a"
}

variable "subnet_cidr" {
  description = "Primary private subnet CIDR."
  type        = string
  default     = "10.60.0.0/20"
}

variable "enable_gke_ranges" {
  description = "Attach secondary Pod and Service IP ranges for running k8s/helm/ai-memory on GKE."
  type        = bool
  default     = true
}

variable "gke_pods_cidr" {
  description = "Secondary CIDR for GKE pods when enable_gke_ranges is true."
  type        = string
  default     = "10.61.0.0/16"
}

variable "gke_services_cidr" {
  description = "Secondary CIDR for GKE services when enable_gke_ranges is true."
  type        = string
  default     = "10.62.0.0/20"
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

variable "machine_type" {
  description = "0-GPU GCE machine type for ai-memory."
  type        = string
  default     = "n2-standard-4"
}

variable "boot_image" {
  description = "Hardened LTS GCE image (Ubuntu 24.04 LTS or Rocky Linux 9)."
  type        = string
  default     = "ubuntu-os-cloud/ubuntu-2404-lts-amd64"
}

variable "data_disk_type" {
  description = "Persistent disk type: pd-ssd or hyperdisk-balanced."
  type        = string
  default     = "pd-ssd"

  validation {
    condition     = contains(["pd-ssd", "hyperdisk-balanced"], var.data_disk_type)
    error_message = "data_disk_type must be 'pd-ssd' or 'hyperdisk-balanced'."
  }
}

variable "data_disk_size_gb" {
  description = "Encrypted persistent data disk size in GiB."
  type        = number
  default     = 100

  validation {
    condition     = var.data_disk_size_gb >= 20 && var.data_disk_size_gb <= 16384
    error_message = "data_disk_size_gb must be between 20 and 16384 GiB."
  }
}

variable "hyperdisk_iops" {
  description = "Provisioned IOPS when data_disk_type = hyperdisk-balanced (3000-16000)."
  type        = number
  default     = 6000

  validation {
    condition     = var.hyperdisk_iops >= 3000 && var.hyperdisk_iops <= 16000
    error_message = "hyperdisk_iops must be between 3000 and 16000."
  }
}

variable "enable_kms" {
  description = "Provision Cloud KMS key ring & auto-rotating CMEK crypto key."
  type        = bool
  default     = true
}

variable "api_allowed_cidrs" {
  description = "Internal CIDRs permitted to call ai-memory mTLS :9077."
  type        = list(string)
  default     = ["10.60.0.0/20"]
}

variable "ephemeral_test" {
  description = "Label resources with ai-memory-ephemeral for out-of-band $0.00/hr teardown."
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
