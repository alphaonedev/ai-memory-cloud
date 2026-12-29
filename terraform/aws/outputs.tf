# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0

output "vpc_id" {
  description = "AWS VPC ID."
  value       = aws_vpc.this.id
}

output "private_subnet_ids" {
  description = "Private subnet IDs (tagged for EKS internal ELB when enable_eks_tags = true)."
  value       = aws_subnet.private[*].id
}

output "kms_key_arn" {
  description = "Customer-managed KMS key ARN used for EBS gp3 and secrets encryption."
  value       = aws_kms_key.this.arn
}

output "app_security_group_id" {
  description = "Security Group ID for ai-memory application nodes / EKS workloads."
  value       = aws_security_group.app.id
}

output "pg19_security_group_id" {
  description = "VPC-internal Security Group ID for PG 19 nodes."
  value       = aws_security_group.pg19.id
}

output "autoscaling_group_name" {
  description = "Name of the EC2 Auto Scaling Group."
  value       = aws_autoscaling_group.app.name
}
