# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0

locals {
  effective_capacity = var.global_config_type == "singleton-cluster" ? 1 : var.desired_capacity

  common_tags = merge(
    {
      Project          = "ai-memory-cloud"
      Environment      = var.environment
      GlobalConfigType = var.global_config_type
      ManagedBy        = "terraform"
    },
    var.ephemeral_test ? {
      EphemeralTag = "ai-memory-ephemeral"
      TTLHours     = tostring(var.ttl_hours)
    } : {}
  )

  eks_subnet_tags = var.enable_eks_tags ? {
    "kubernetes.io/role/internal-elb"               = "1"
    "kubernetes.io/cluster/${var.eks_cluster_name}" = "shared"
  } : {}

  # Disk-backed cloud-init bootstrap (ZERO /tmp, /var/tmp, or /dev/shm usage)
  user_data_b64 = base64encode(<<-EOT
    #cloud-config
    runcmd:
      - install -d -m 2770 /var/lib/ai-memory /var/lib/ai-memory/scratch /var/lib/ai-memory/cache
      - install -d -m 0700 /etc/ai-memory/operator-ca
      - install -d -m 0750 /etc/ai-memory/runtime-certs
  EOT
  )
}

resource "aws_kms_key" "this" {
  description             = "Customer-managed KMS key for ${var.name_prefix}-${var.environment} EBS & secrets encryption"
  deletion_window_in_days = 30
  enable_key_rotation     = true
  tags                    = merge(local.common_tags, { Name = "${var.name_prefix}-${var.environment}-kms" })
}

resource "aws_kms_alias" "this" {
  name          = "alias/${var.name_prefix}-${var.environment}"
  target_key_id = aws_kms_key.this.key_id
}

resource "aws_vpc" "this" {
  cidr_block           = var.vpc_cidr
  enable_dns_hostnames = true
  enable_dns_support   = true
  tags                 = merge(local.common_tags, { Name = "${var.name_prefix}-${var.environment}-vpc" })
}

resource "aws_subnet" "private" {
  count                   = length(var.private_subnet_cidrs)
  vpc_id                  = aws_vpc.this.id
  cidr_block              = var.private_subnet_cidrs[count.index]
  availability_zone       = var.availability_zones[count.index % length(var.availability_zones)]
  map_public_ip_on_launch = false

  tags = merge(
    local.common_tags,
    local.eks_subnet_tags,
    { Name = "${var.name_prefix}-${var.environment}-private-${count.index + 1}" }
  )
}

resource "aws_security_group" "app" {
  name        = "${var.name_prefix}-${var.environment}-app-sg"
  description = "Hardened security group for ai-memory EC2/ASG or EKS nodes"
  vpc_id      = aws_vpc.this.id

  ingress {
    description = "ai-memory mTLS HTTPS API"
    from_port   = 9077
    to_port     = 9077
    protocol    = "tcp"
    cidr_blocks = var.api_allowed_cidrs
  }

  dynamic "ingress" {
    for_each = length(var.ssh_allowed_cidrs) > 0 ? [1] : []
    content {
      description = "Scoped private bastion SSH"
      from_port   = 22
      to_port     = 22
      protocol    = "tcp"
      cidr_blocks = var.ssh_allowed_cidrs
    }
  }

  egress {
    description = "HTTPS egress for internal endpoints / package mirrors"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "Private VPC PG 19 egress"
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = [var.vpc_cidr]
  }

  tags = merge(local.common_tags, { Name = "${var.name_prefix}-${var.environment}-app-sg" })
}

resource "aws_security_group" "pg19" {
  name        = "${var.name_prefix}-${var.environment}-pg19-sg"
  description = "Strict VPC-internal security group for PG 19 + AGE 1.7 + pgvector 1.0"
  vpc_id      = aws_vpc.this.id

  ingress {
    description     = "PostgreSQL 19 TLSv1.3 strictly from ai-memory app SG"
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.app.id]
  }

  egress {
    description = "HTTPS package/registry egress"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = merge(local.common_tags, { Name = "${var.name_prefix}-${var.environment}-pg19-sg" })
}

resource "aws_launch_template" "app" {
  name_prefix   = "${var.name_prefix}-${var.environment}-"
  image_id      = var.ami_id
  instance_type = var.instance_type
  key_name      = var.ssh_key_name != "" ? var.ssh_key_name : null
  user_data     = local.user_data_b64

  vpc_security_group_ids = [aws_security_group.app.id]

  # Enforce IMDSv2 strictly (defense against SSRF credential theft)
  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  block_device_mappings {
    device_name = "/dev/xvda"
    ebs {
      volume_type           = "gp3"
      volume_size           = 30
      iops                  = 3000
      throughput            = 125
      encrypted             = true
      kms_key_id            = aws_kms_key.this.arn
      delete_on_termination = true
    }
  }

  block_device_mappings {
    device_name = "/dev/sdf"
    ebs {
      volume_type           = "gp3"
      volume_size           = var.ebs_volume_size_gb
      iops                  = var.ebs_iops
      throughput            = var.ebs_throughput_mbps
      encrypted             = true
      kms_key_id            = aws_kms_key.this.arn
      delete_on_termination = false
    }
  }

  tag_specifications {
    resource_type = "instance"
    tags          = merge(local.common_tags, { Name = "${var.name_prefix}-${var.environment}-node" })
  }

  tag_specifications {
    resource_type = "volume"
    tags          = merge(local.common_tags, { Name = "${var.name_prefix}-${var.environment}-ebs-gp3" })
  }

  tags = local.common_tags
}

resource "aws_autoscaling_group" "app" {
  name                = "${var.name_prefix}-${var.environment}-asg"
  vpc_zone_identifier = aws_subnet.private[*].id
  desired_capacity    = local.effective_capacity
  min_size            = local.effective_capacity
  max_size            = var.global_config_type == "singleton-cluster" ? 1 : max(local.effective_capacity, 4)

  launch_template {
    id      = aws_launch_template.app.id
    version = "$Latest"
  }

  dynamic "tag" {
    for_each = local.common_tags
    content {
      key                 = tag.key
      value               = tag.value
      propagate_at_launch = true
    }
  }
}
