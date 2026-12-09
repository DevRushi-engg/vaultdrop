data "aws_caller_identity" "current" {}

locals {
  common_tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = var.project
  }

  resolved_bucket_name = var.bucket_name != "" ? var.bucket_name : "vaultdrop-storage-${data.aws_caller_identity.current.account_id}"
}

resource "aws_s3_bucket" "vault_storage" {
  bucket = local.resolved_bucket_name
  tags   = local.common_tags
}

resource "aws_s3_bucket_versioning" "vault_storage_versioning" {
  bucket = aws_s3_bucket.vault_storage.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_public_access_block" "vault_storage_block" {
  bucket = aws_s3_bucket.vault_storage.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_dynamodb_table" "vault_metadata" {
  name         = var.dynamodb_table_name
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "file_id"

  attribute {
    name = "file_id"
    type = "S"
  }

  tags = local.common_tags
}

resource "aws_vpc" "vault_vpc" {
  cidr_block           = "10.0.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = merge(local.common_tags, {
    Name = "vaultdrop-vpc"
  })
}

resource "aws_security_group" "vault_app_sg" {
  name        = "vaultdrop-app-sg"
  description = "Restrict VaultDrop SaaS ingress to HTTPS from internal VPC CIDR"
  vpc_id      = aws_vpc.vault_vpc.id

  ingress {
    description = "HTTPS from internal VPC network"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["10.0.0.0/16"]
  }

  egress {
    description = "Allow outbound traffic"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = local.common_tags
}
