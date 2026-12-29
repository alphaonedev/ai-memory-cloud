# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0

variable "environment" {
  description = "Deployment environment label (e.g., prod-dc1, staging, lab)."
  type        = string
  default     = "prod-dc1"
}

variable "output_dir" {
  description = "Disk-backed directory where metal/ansible inventory and group_vars will be rendered (NEVER /tmp or /dev/shm)."
  type        = string
  default     = "./generated-ansible"

  validation {
    condition     = !startswith(var.output_dir, "/tmp") && !startswith(var.output_dir, "/var/tmp") && !startswith(var.output_dir, "/dev/shm")
    error_message = "output_dir must be disk-backed and must never point to /tmp, /var/tmp, or /dev/shm."
  }
}

variable "nodes" {
  description = "Bare-metal MaaS, Libvirt, or SSH-accessible Linux hosts to wire into metal/ansible."
  type = list(object({
    name         = string
    ansible_host = string
    ansible_user = string
    os_family    = string # ubuntu2404 | rhel9 | rocky9 | fedora
    mode         = string # enterprise-fed | singleton-cluster
    luks_device  = optional(string, "")
  }))

  validation {
    condition     = length(var.nodes) > 0
    error_message = "At least one bare-metal node definition must be provided."
  }

  validation {
    condition = alltrue([
      for n in var.nodes :
      contains(["ubuntu2404", "rhel9", "rocky9", "fedora"], n.os_family) &&
      contains(["enterprise-fed", "singleton-cluster"], n.mode)
    ])
    error_message = "Each node must set os_family in [ubuntu2404, rhel9, rocky9, fedora] and mode in [enterprise-fed, singleton-cluster]."
  }
}

variable "ai_memory_profile" {
  description = "Runtime profile passed to metal/ansible (full or minimal)."
  type        = string
  default     = "full"
}

variable "ai_memory_topology" {
  description = "3-role 0-GPU topology (T1-local-cpu | T2-hybrid | T3-internal-airgap | T4-cloud-gateway)."
  type        = string
  default     = "T3-internal-airgap"

  validation {
    condition = contains(
      ["T1-local-cpu", "T2-hybrid", "T3-internal-airgap", "T4-cloud-gateway"],
      var.ai_memory_topology
    )
    error_message = "ai_memory_topology must be one of T1-local-cpu, T2-hybrid, T3-internal-airgap, T4-cloud-gateway."
  }
}

variable "ai_memory_egress_mode" {
  description = "Host firewall egress posture: air-gapped-internal or external-gateway-allowlist."
  type        = string
  default     = "air-gapped-internal"

  validation {
    condition     = contains(["air-gapped-internal", "external-gateway-allowlist"], var.ai_memory_egress_mode)
    error_message = "ai_memory_egress_mode must be 'air-gapped-internal' or 'external-gateway-allowlist'."
  }
}

variable "ssh_allowed_cidrs" {
  description = "Management bastion CIDRs allowed to reach SSH :22 (never 0.0.0.0/0)."
  type        = list(string)
  default     = ["10.0.0.0/8", "192.168.0.0/16"]

  validation {
    condition     = length(var.ssh_allowed_cidrs) > 0 && !contains(var.ssh_allowed_cidrs, "0.0.0.0/0")
    error_message = "ssh_allowed_cidrs must be non-empty and must not include 0.0.0.0/0."
  }
}

variable "allowed_egress_cidrs" {
  description = "Optional allowlisted inference/registry CIDRs when ai_memory_egress_mode = external-gateway-allowlist."
  type        = list(string)
  default     = []
}

variable "embedding_provider" {
  description = "Embedding provider: local-cpu or openai-compatible."
  type        = string
  default     = "local-cpu"
}

variable "embedding_model" {
  description = "Embedding model identifier."
  type        = string
  default     = "all-MiniLM-L6-v2"
}

variable "llm_base_url" {
  description = "Optional internal/external OpenAI-compatible backend LLM base URL (0 GPU on memory host)."
  type        = string
  default     = ""
}

variable "llm_model" {
  description = "Optional backend LLM model identifier."
  type        = string
  default     = ""
}
