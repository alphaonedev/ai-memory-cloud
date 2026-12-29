# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0

variable "environment" {
  description = "Deployment environment label (e.g., prod, staging, ephemeral)."
  type        = string
  default     = "prod"
}

variable "name_prefix" {
  description = "Prefix applied to all DigitalOcean resources."
  type        = string
  default     = "ai-memory"
}

variable "region" {
  description = "DigitalOcean datacenter slug."
  type        = string
  default     = "nyc3"
}

variable "vpc_ip_range" {
  description = "Private VPC CIDR block."
  type        = string
  default     = "10.42.0.0/20"
}

variable "global_config_type" {
  description = "Global Config Type: enterprise-fed (PG 19) or singleton-cluster (SQLite WAL)."
  type        = string
  default     = "enterprise-fed"

  validation {
    condition     = contains(["singleton-cluster", "enterprise-fed"], var.global_config_type)
    error_message = "global_config_type must be 'singleton-cluster' or 'enterprise-fed'."
  }
}

variable "droplet_image" {
  description = "Hardened LTS OS image slug (Ubuntu 24.04 LTS or Rocky Linux 9)."
  type        = string
  default     = "ubuntu-24-04-x64"

  validation {
    condition     = contains(["ubuntu-24-04-x64", "rockylinux-9-x64"], var.droplet_image)
    error_message = "droplet_image must be ubuntu-24-04-x64 (AppArmor) or rockylinux-9-x64 (SELinux)."
  }
}

variable "app_node_count" {
  description = "Number of 0-GPU ai-memory application Droplets (strictly 1 for singleton-cluster)."
  type        = number
  default     = 1

  validation {
    condition     = var.app_node_count >= 1 && var.app_node_count <= 10
    error_message = "app_node_count must be between 1 and 10."
  }
}

variable "app_droplet_size" {
  description = "0-GPU CPU-optimized Droplet size for ai-memory."
  type        = string
  default     = "c-4"
}

variable "pg19_droplet_size" {
  description = "0-GPU Droplet size for dedicated self-hosted PG 19 + AGE 1.7 + pgvector 1.0."
  type        = string
  default     = "g-4vcpu-16gb"
}

variable "enable_self_hosted_pg19" {
  description = "Provision a private VPC Droplet + NVMe volume for certified PG 19 + AGE 1.7 + pgvector 1.0."
  type        = bool
  default     = true
}

variable "enable_managed_pg" {
  description = "Optional DigitalOcean Managed PostgreSQL cluster (note: self-hosted PG 19 is required for AGE 1.7 + pgvector 1.0 parity)."
  type        = bool
  default     = false
}

variable "enable_droplets" {
  description = "Provision standalone Linux Droplets (set false for DOKS-only Kubernetes deployments)."
  type        = bool
  default     = true
}

variable "enable_doks" {
  description = "Optional DigitalOcean Kubernetes (DOKS) cluster for running k8s/helm/ai-memory."
  type        = bool
  default     = false
}

variable "doks_version" {
  description = "Pinned DOKS Kubernetes version slug when enable_doks is true."
  type        = string
  default     = "1.36.6-do.4"
}

variable "doks_node_size" {
  description = "0-GPU DOKS worker node size."
  type        = string
  default     = "s-4vcpu-8gb"
}

variable "doks_node_count" {
  description = "Initial number of DOKS worker nodes."
  type        = number
  default     = 2
}

variable "data_volume_size_gb" {
  description = "Encrypted NVMe block volume size (GiB) per node."
  type        = number
  default     = 100

  validation {
    condition     = var.data_volume_size_gb >= 20 && var.data_volume_size_gb <= 4000
    error_message = "data_volume_size_gb must be between 20 and 4000 GiB."
  }
}

variable "ssh_key_fingerprints" {
  description = "List of pre-registered DigitalOcean SSH key fingerprints (required when enable_droplets = true; never embed private keys)."
  type        = list(string)
  default     = []
}

variable "ssh_allowed_cidrs" {
  description = "Operator CIDR blocks allowed to reach SSH :22 (required when enable_droplets = true; never allow 0.0.0.0/0)."
  type        = list(string)
  default     = []

  validation {
    condition     = !contains(var.ssh_allowed_cidrs, "0.0.0.0/0")
    error_message = "ssh_allowed_cidrs must not include 0.0.0.0/0."
  }
}

variable "api_allowed_cidrs" {
  description = "Client CIDR blocks allowed to reach ai-memory mTLS :9077."
  type        = list(string)
  default     = ["10.42.0.0/20"]
}

variable "ephemeral_test" {
  description = "Stamp resources with mandatory ai-memory-ephemeral tag for out-of-band $0.00/hr teardown."
  type        = bool
  default     = false
}

variable "ttl_hours" {
  description = "Out-of-band janitor TTL in hours for ephemeral runs (1-2 hours max)."
  type        = number
  default     = 2

  validation {
    condition     = var.ttl_hours >= 1 && var.ttl_hours <= 2
    error_message = "ttl_hours must be between 1 and 2 hours to uphold Gate 7 ephemeral hygiene."
  }
}
