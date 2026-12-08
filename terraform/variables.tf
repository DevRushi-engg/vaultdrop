variable "aws_region" {
  description = "AWS region for VaultDrop infrastructure"
  type        = string
  default     = "us-east-1"
}

variable "bucket_name" {
  description = "Optional custom S3 bucket name; defaults to vaultdrop-storage-<account_id> when empty"
  type        = string
  default     = ""
}

variable "dynamodb_table_name" {
  description = "DynamoDB table name for VaultDrop file audit metadata"
  type        = string
  default     = "vaultdrop-file-metadata"
}

variable "environment" {
  description = "Deployment environment tag"
  type        = string
  default     = "production"
}

variable "project" {
  description = "Project tag"
  type        = string
  default     = "vaultdrop"
}
