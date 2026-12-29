# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0

locals {
  effective_app_count = var.enable_droplets ? (var.global_config_type == "singleton-cluster" ? 1 : var.app_node_count) : 0
  deploy_pg19_node    = var.enable_droplets && var.global_config_type == "enterprise-fed" && var.enable_self_hosted_pg19 && !var.enable_managed_pg

  base_tags = compact([
    var.name_prefix,
    "env-${var.environment}",
    "mode-${var.global_config_type}",
    "managed-by-terraform",
    var.ephemeral_test ? "ai-memory-ephemeral" : "",
    var.ephemeral_test ? "ttl-hours-${var.ttl_hours}" : "",
  ])

  # Disk-backed cloud-init bootstrap (ZERO /tmp, /var/tmp, or /dev/shm writes)
  cloud_init_user_data = <<-EOT
    #cloud-config
    package_update: true
    runcmd:
      - install -d -m 2770 /var/lib/ai-memory /var/lib/ai-memory/scratch /var/lib/ai-memory/cache
      - install -d -m 0700 /etc/ai-memory/operator-ca
      - install -d -m 0750 /etc/ai-memory/runtime-certs
  EOT
}

resource "digitalocean_vpc" "this" {
  name     = "${var.name_prefix}-${var.environment}-vpc"
  region   = var.region
  ip_range = var.vpc_ip_range
}

resource "digitalocean_droplet" "app" {
  count      = local.effective_app_count
  name       = "${var.name_prefix}-${var.environment}-app-${count.index + 1}"
  region     = var.region
  size       = var.app_droplet_size
  image      = var.droplet_image
  vpc_uuid   = digitalocean_vpc.this.id
  ssh_keys   = var.ssh_key_fingerprints
  monitoring = true
  ipv6       = false
  user_data  = local.cloud_init_user_data
  tags       = concat(local.base_tags, ["role-app"])

  lifecycle {
    precondition {
      condition     = length(var.ssh_key_fingerprints) > 0
      error_message = "At least one SSH key fingerprint must be supplied when enable_droplets is true."
    }
  }
}

resource "digitalocean_volume" "app_data" {
  count                   = local.effective_app_count
  region                  = var.region
  name                    = "${var.name_prefix}-${var.environment}-app-data-${count.index + 1}"
  size                    = var.data_volume_size_gb
  initial_filesystem_type = "ext4"
  description             = "Persistent disk-backed ai-memory data volume (zero tmpfs)"
  tags                    = concat(local.base_tags, ["role-app-data"])
}

resource "digitalocean_volume_attachment" "app_data" {
  count      = local.effective_app_count
  droplet_id = digitalocean_droplet.app[count.index].id
  volume_id  = digitalocean_volume.app_data[count.index].id
}

resource "digitalocean_droplet" "pg19" {
  count      = local.deploy_pg19_node ? 1 : 0
  name       = "${var.name_prefix}-${var.environment}-pg19-01"
  region     = var.region
  size       = var.pg19_droplet_size
  image      = var.droplet_image
  vpc_uuid   = digitalocean_vpc.this.id
  ssh_keys   = var.ssh_key_fingerprints
  monitoring = true
  ipv6       = false
  user_data  = local.cloud_init_user_data
  tags       = concat(local.base_tags, ["role-pg19"])
}

resource "digitalocean_volume" "pg19_data" {
  count                   = local.deploy_pg19_node ? 1 : 0
  region                  = var.region
  name                    = "${var.name_prefix}-${var.environment}-pg19-data-01"
  size                    = var.data_volume_size_gb
  initial_filesystem_type = "ext4"
  description             = "Persistent PG 19 + AGE 1.7 + pgvector 1.0 data volume (mmap, zero /dev/shm)"
  tags                    = concat(local.base_tags, ["role-pg19-data"])
}

resource "digitalocean_volume_attachment" "pg19_data" {
  count      = local.deploy_pg19_node ? 1 : 0
  droplet_id = digitalocean_droplet.pg19[0].id
  volume_id  = digitalocean_volume.pg19_data[0].id
}

resource "digitalocean_firewall" "app" {
  count       = local.effective_app_count > 0 ? 1 : 0
  name        = "${var.name_prefix}-${var.environment}-app-fw"
  droplet_ids = digitalocean_droplet.app[*].id

  lifecycle {
    precondition {
      condition     = length(var.ssh_allowed_cidrs) > 0
      error_message = "ssh_allowed_cidrs must be non-empty when enable_droplets is true."
    }
  }

  inbound_rule {
    protocol         = "tcp"
    port_range       = "22"
    source_addresses = var.ssh_allowed_cidrs
  }

  inbound_rule {
    protocol         = "tcp"
    port_range       = "9077"
    source_addresses = var.api_allowed_cidrs
  }

  outbound_rule {
    protocol              = "tcp"
    port_range            = "443"
    destination_addresses = ["0.0.0.0/0"]
  }

  outbound_rule {
    protocol              = "tcp"
    port_range            = "5432"
    destination_addresses = [var.vpc_ip_range]
  }

  outbound_rule {
    protocol              = "udp"
    port_range            = "53"
    destination_addresses = ["0.0.0.0/0"]
  }
}

resource "digitalocean_firewall" "pg19" {
  count       = local.deploy_pg19_node ? 1 : 0
  name        = "${var.name_prefix}-${var.environment}-pg19-fw"
  droplet_ids = digitalocean_droplet.pg19[*].id

  inbound_rule {
    protocol         = "tcp"
    port_range       = "22"
    source_addresses = var.ssh_allowed_cidrs
  }

  # PG 19 :5432 is strictly reachable from app Droplets inside the private VPC
  inbound_rule {
    protocol           = "tcp"
    port_range         = "5432"
    source_droplet_ids = digitalocean_droplet.app[*].id
  }

  outbound_rule {
    protocol              = "tcp"
    port_range            = "443"
    destination_addresses = ["0.0.0.0/0"]
  }

  outbound_rule {
    protocol              = "udp"
    port_range            = "53"
    destination_addresses = ["0.0.0.0/0"]
  }
}

resource "digitalocean_database_cluster" "managed_pg" {
  count                = var.global_config_type == "enterprise-fed" && var.enable_managed_pg ? 1 : 0
  name                 = "${var.name_prefix}-${var.environment}-pg"
  engine               = "pg"
  version              = "16"
  size                 = "db-s-2vcpu-4gb"
  region               = var.region
  node_count           = 1
  private_network_uuid = digitalocean_vpc.this.id
  tags                 = concat(local.base_tags, ["role-managed-pg"])
}

resource "digitalocean_kubernetes_cluster" "doks" {
  count                            = var.enable_doks ? 1 : 0
  name                             = "${var.name_prefix}-${var.environment}-doks"
  region                           = var.region
  version                          = var.doks_version
  vpc_uuid                         = digitalocean_vpc.this.id
  destroy_all_associated_resources = var.ephemeral_test
  tags                             = concat(local.base_tags, ["role-doks"])

  node_pool {
    name       = "${var.name_prefix}-cpu-pool"
    size       = var.doks_node_size
    node_count = var.doks_node_count
    tags       = concat(local.base_tags, ["role-doks-worker"])
  }
}
