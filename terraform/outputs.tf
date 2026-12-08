output "s3_bucket_name" {
  description = "VaultDrop S3 storage bucket name"
  value       = aws_s3_bucket.vault_storage.bucket
}

output "s3_bucket_arn" {
  description = "VaultDrop S3 storage bucket ARN"
  value       = aws_s3_bucket.vault_storage.arn
}

output "dynamodb_table_name" {
  description = "VaultDrop DynamoDB metadata table name"
  value       = aws_dynamodb_table.vault_metadata.name
}

output "security_group_id" {
  description = "VaultDrop application security group ID"
  value       = aws_security_group.vault_app_sg.id
}
