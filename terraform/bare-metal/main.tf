# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0

locals {
  ubuntu_nodes = [for n in var.nodes : n if n.os_family == "ubuntu2404"]
  rhel_nodes   = [for n in var.nodes : n if contains(["rhel9", "rocky9", "fedora"], n.os_family)]
}

resource "local_file" "ansible_inventory" {
  filename        = "${var.output_dir}/inventory.ini"
  file_permission = "0640"
  content = templatefile("${path.module}/templates/inventory.ini.tftpl", {
    environment  = var.environment
    ubuntu_nodes = local.ubuntu_nodes
    rhel_nodes   = local.rhel_nodes
    profile      = var.ai_memory_profile
    topology     = var.ai_memory_topology
    egress_mode  = var.ai_memory_egress_mode
  })
}

resource "local_file" "ansible_group_vars" {
  filename        = "${var.output_dir}/group_vars/ai_memory_fleet.yml"
  file_permission = "0640"
  content = templatefile("${path.module}/templates/group_vars.yml.tftpl", {
    environment          = var.environment
    profile              = var.ai_memory_profile
    topology             = var.ai_memory_topology
    egress_mode          = var.ai_memory_egress_mode
    ssh_allowed_cidrs    = var.ssh_allowed_cidrs
    allowed_egress_cidrs = var.allowed_egress_cidrs
    embedding_provider   = var.embedding_provider
    embedding_model      = var.embedding_model
    llm_base_url         = var.llm_base_url
    llm_model            = var.llm_model
  })
}

resource "local_file" "maas_cloud_init" {
  filename        = "${var.output_dir}/cloud-init-maas.yml"
  file_permission = "0640"
  content = templatefile("${path.module}/templates/cloud-init.yml.tftpl", {
    environment = var.environment
  })
}
