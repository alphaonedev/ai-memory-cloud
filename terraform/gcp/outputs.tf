# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0

output "vpc_self_link" {
  description = "Custom GCP VPC self-link."
  value       = google_compute_network.this.self_link
}

output "subnet_self_link" {
  description = "Private subnet self-link (with optional GKE secondary Pod/Service ranges)."
  value       = google_compute_subnetwork.private.self_link
}

output "kms_crypto_key_id" {
  description = "Cloud KMS CMEK crypto key ID (if enable_kms = true)."
  value       = length(google_kms_crypto_key.disk) > 0 ? google_kms_crypto_key.disk[0].id : null
}

output "data_disk_id" {
  description = "Encrypted PD-SSD / Hyperdisk data volume ID."
  value       = google_compute_disk.data.id
}

output "instance_internal_ip" {
  description = "Private VPC IPv4 address of the Shielded GCE ai-memory instance."
  value       = google_compute_instance.app.network_interface[0].network_ip
}
