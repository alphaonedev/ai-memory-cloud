# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0

locals {
  common_labels = merge(
    {
      project            = "ai-memory-cloud"
      environment        = var.environment
      global_config_type = replace(var.global_config_type, "-", "_")
      managed_by         = "terraform"
    },
    var.ephemeral_test ? {
      ephemeral = "ai-memory-ephemeral"
      ttl_hours = tostring(var.ttl_hours)
    } : {}
  )

  # Disk-backed cloud-init bootstrap (ZERO /tmp, /var/tmp, or /dev/shm usage)
  cloud_init_user_data = <<-EOT
    #cloud-config
    runcmd:
      - install -d -m 2770 /var/lib/ai-memory /var/lib/ai-memory/scratch /var/lib/ai-memory/cache
      - install -d -m 0700 /etc/ai-memory/operator-ca
      - install -d -m 0750 /etc/ai-memory/runtime-certs
  EOT
}

resource "google_compute_network" "this" {
  name                    = "${var.name_prefix}-${var.environment}-vpc"
  project                 = var.project_id
  auto_create_subnetworks = false
}

resource "google_compute_subnetwork" "private" {
  name                     = "${var.name_prefix}-${var.environment}-subnet"
  project                  = var.project_id
  region                   = var.region
  network                  = google_compute_network.this.id
  ip_cidr_range            = var.subnet_cidr
  private_ip_google_access = true

  dynamic "secondary_ip_range" {
    for_each = var.enable_gke_ranges ? [
      {
        range_name    = "${var.name_prefix}-gke-pods"
        ip_cidr_range = var.gke_pods_cidr
      },
      {
        range_name    = "${var.name_prefix}-gke-services"
        ip_cidr_range = var.gke_services_cidr
      },
    ] : []
    content {
      range_name    = secondary_ip_range.value.range_name
      ip_cidr_range = secondary_ip_range.value.ip_cidr_range
    }
  }
}

resource "google_compute_firewall" "allow_iap_ssh" {
  name          = "${var.name_prefix}-${var.environment}-allow-iap-ssh"
  project       = var.project_id
  network       = google_compute_network.this.name
  direction     = "INGRESS"
  priority      = 1000
  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["ai-memory-app", "ai-memory-pg19"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

resource "google_compute_firewall" "allow_api" {
  name          = "${var.name_prefix}-${var.environment}-allow-api"
  project       = var.project_id
  network       = google_compute_network.this.name
  direction     = "INGRESS"
  priority      = 1000
  source_ranges = var.api_allowed_cidrs
  target_tags   = ["ai-memory-app"]

  allow {
    protocol = "tcp"
    ports    = ["9077"]
  }
}

resource "google_compute_firewall" "allow_pg19_internal" {
  name        = "${var.name_prefix}-${var.environment}-allow-pg19-internal"
  project     = var.project_id
  network     = google_compute_network.this.name
  direction   = "INGRESS"
  priority    = 1000
  source_tags = ["ai-memory-app"]
  target_tags = ["ai-memory-pg19"]

  allow {
    protocol = "tcp"
    ports    = ["5432"]
  }
}

resource "google_kms_key_ring" "this" {
  count    = var.enable_kms ? 1 : 0
  name     = "${var.name_prefix}-${var.environment}-keyring"
  project  = var.project_id
  location = var.region
}

resource "google_kms_crypto_key" "disk" {
  count           = var.enable_kms ? 1 : 0
  name            = "${var.name_prefix}-${var.environment}-disk-key"
  key_ring        = google_kms_key_ring.this[0].id
  rotation_period = "7776000s" # 90-day automatic CMEK rotation
  labels          = local.common_labels
}

resource "google_compute_disk" "data" {
  name             = "${var.name_prefix}-${var.environment}-data-01"
  project          = var.project_id
  zone             = var.zone
  type             = var.data_disk_type
  size             = var.data_disk_size_gb
  provisioned_iops = var.data_disk_type == "hyperdisk-balanced" ? var.hyperdisk_iops : null
  labels           = local.common_labels

  dynamic "disk_encryption_key" {
    for_each = var.enable_kms ? [1] : []
    content {
      kms_key_self_link = google_kms_crypto_key.disk[0].id
    }
  }
}

resource "google_compute_instance" "app" {
  name         = "${var.name_prefix}-${var.environment}-app-01"
  project      = var.project_id
  zone         = var.zone
  machine_type = var.machine_type
  tags         = ["ai-memory-app"]
  labels       = local.common_labels

  boot_disk {
    initialize_params {
      image = var.boot_image
      size  = 30
      type  = "pd-ssd"
    }
  }

  attached_disk {
    source      = google_compute_disk.data.id
    device_name = "ai-memory-data"
  }

  # Private-only network interface (no public external IP by default)
  network_interface {
    subnetwork = google_compute_subnetwork.private.id
  }

  shielded_instance_config {
    enable_secure_boot          = true
    enable_vtpm                 = true
    enable_integrity_monitoring = true
  }

  metadata = {
    enable-oslogin         = "TRUE"
    block-project-ssh-keys = "TRUE"
    user-data              = local.cloud_init_user_data
  }
}
