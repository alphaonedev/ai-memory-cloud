# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0

output "vpc_id" {
  description = "DigitalOcean private VPC UUID."
  value       = digitalocean_vpc.this.id
}

output "app_private_ips" {
  description = "Private VPC IPv4 addresses of ai-memory app Droplets."
  value       = digitalocean_droplet.app[*].ipv4_address_private
}

output "app_public_ips" {
  description = "Public IPv4 addresses of ai-memory app Droplets (for SSH/Ansible handoff)."
  value       = digitalocean_droplet.app[*].ipv4_address
}

output "pg19_private_ip" {
  description = "Private VPC IPv4 address of the self-hosted PG 19 Droplet (if enabled)."
  value       = length(digitalocean_droplet.pg19) > 0 ? digitalocean_droplet.pg19[0].ipv4_address_private : null
}

output "doks_cluster_id" {
  description = "Optional DOKS cluster ID (when enable_doks = true)."
  value       = length(digitalocean_kubernetes_cluster.doks) > 0 ? digitalocean_kubernetes_cluster.doks[0].id : null
}

output "doks_cluster_name" {
  description = "Optional DOKS cluster name (when enable_doks = true)."
  value       = length(digitalocean_kubernetes_cluster.doks) > 0 ? digitalocean_kubernetes_cluster.doks[0].name : null
}

output "ansible_inventory_group" {
  description = "Matching metal/ansible inventory group for the selected droplet_image."
  value       = var.droplet_image == "ubuntu-24-04-x64" ? "ubuntu_2404_nodes" : "rhel9_rocky9_fedora_nodes"
}
