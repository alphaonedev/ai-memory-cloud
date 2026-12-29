# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0

variable "environment" {
  description = "Deployment environment label (e.g., prod, staging, ephemeral)."
  type        = string
  default     = "prod"
}

variable "name_prefix" {
  description = "Prefix applied to AWS resources."
  type        = string
  default     = "ai-memory"
}

variable "vpc_cidr" {
  description = "VPC CIDR block."
  type        = string
  default     = "10.50.0.0/16"
}

variable "private_subnet_cidrs" {
  description = "Private subnet CIDRs across availability zones."
  type        = list(string)
  default     = ["10.50.10.0/24", "10.50.20.0/24"]

  validation {
    condition     = length(var.private_subnet_cidrs) >= 2
    error_message = "At least two private subnets across AZs are required."
  }
}

variable "availability_zones" {
  description = "AWS availability zones corresponding to private_subnet_cidrs."
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]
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

variable "ami_id" {
  description = "Hardened LTS Linux AMI ID (Ubuntu 24.04 LTS or RHEL 9 / Rocky 9 in target region)."
  type        = string

  validation {
    condition     = can(regex("^ami-[0-9a-f]{8,17}$", var.ami_id))
    error_message = "ami_id must be a valid AWS AMI identifier (ami-...)."
  }
}

variable "instance_type" {
  description = "0-GPU EC2 instance type for ai-memory."
  type        = string
  default     = "c7i.xlarge"
}

variable "desired_capacity" {
  description = "Desired ASG instance count (strictly pinned to 1 for singleton-cluster)."
  type        = number
  default     = 2

  validation {
    condition     = var.desired_capacity >= 1 && var.desired_capacity <= 12
    error_message = "desired_capacity must be between 1 and 12."
  }
}

variable "ebs_volume_size_gb" {
  description = "Encrypted EBS gp3 data volume size in GiB."
  type        = number
  default     = 100

  validation {
    condition     = var.ebs_volume_size_gb >= 20 && var.ebs_volume_size_gb <= 16384
    error_message = "ebs_volume_size_gb must be between 20 and 16384 GiB."
  }
}

variable "ebs_iops" {
  description = "Provisioned gp3 IOPS (production floor: 3000-16000 IOPS)."
  type        = number
  default     = 6000

  validation {
    condition     = var.ebs_iops >= 3000 && var.ebs_iops <= 16000
    error_message = "ebs_iops must be between 3000 and 16000 for EBS gp3."
  }
}

variable "ebs_throughput_mbps" {
  description = "Provisioned gp3 throughput in MB/s (125-1000)."
  type        = number
  default     = 250

  validation {
    condition     = var.ebs_throughput_mbps >= 125 && var.ebs_throughput_mbps <= 1000
    error_message = "ebs_throughput_mbps must be between 125 and 1000 MB/s."
  }
}

variable "ssh_key_name" {
  description = "Pre-existing EC2 key pair name (empty disables key pair attachment in favor of SSM)."
  type        = string
  default     = ""
}

variable "api_allowed_cidrs" {
  description = "Private CIDRs permitted to reach ai-memory mTLS :9077."
  type        = list(string)
  default     = ["10.50.0.0/16"]
}

variable "ssh_allowed_cidrs" {
  description = "Private bastion CIDRs permitted to reach SSH :22 (leave empty to enforce SSM Session Manager only)."
  type        = list(string)
  default     = []

  validation {
    condition     = !contains(var.ssh_allowed_cidrs, "0.0.0.0/0")
    error_message = "ssh_allowed_cidrs must never include 0.0.0.0/0."
  }
}

variable "enable_eks_tags" {
  description = "Attach EKS-ready internal subnet discovery tags for running k8s/helm/ai-memory on EKS."
  type        = bool
  default     = true
}

variable "eks_cluster_name" {
  description = "Optional EKS cluster name used when enable_eks_tags is true."
  type        = string
  default     = "ai-memory-eks"
}

variable "ephemeral_test" {
  description = "Stamp resources with ai-memory-ephemeral tag for out-of-band $0.00/hr janitor teardown."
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
