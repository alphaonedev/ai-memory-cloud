<!--
Copyright 2026 AlphaOne LLC
SPDX-License-Identifier: Apache-2.0
-->

# AWS Terraform / OpenTofu Module (`terraform/aws/`)

Provisions a private AWS VPC, multi-AZ private subnets (EKS-ready tags), customer-managed auto-rotating KMS key, hardened app + PG 19 Security Groups, and an IMDSv2-enforced EC2 Auto Scaling Group backed by KMS-encrypted EBS `gp3` (`3,000–16,000` IOPS).

- **Zero NAT Gateways by default** to respect Gate 7 `$0.00/hr` ephemeral smoke hygiene (use VPC Interface Endpoints for SSM/KMS/ECR in air-gapped production).
- Authenticate via AWS IAM Role / OIDC (`AWS_ROLE_ARN` / `AWS_REGION`) — never commit static access keys.

```bash
cd terraform/aws
terraform init
terraform plan -var='ami_id=ami-0123456789abcdef0'
```
