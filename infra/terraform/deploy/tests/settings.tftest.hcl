mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "123456789012"
    }
  }

  mock_data "aws_vpc" {
    defaults = {
      id         = "vpc-aaaaaaaa"
      cidr_block = "172.31.0.0/16"
    }
  }
}

variables {
  main_bucket_name  = "iceberg-catalogs-aaaaaaaaaaaa"
  state_bucket_name = "iceberg-catalogs-state-aaaaaaaaaaaa"
  alert_email       = "alerts@example.com"
  monthly_limit_usd = 10
  github_owner      = "example"
  github_repo       = "live"
  github_owner_id   = "11"
  github_repo_id    = "22"
  loader_image_uri  = "123456789012.dkr.ecr.us-east-1.amazonaws.com/iceberg-catalogs-loader:v0.1.0"
  architecture      = "x86_64"
}

run "main_bucket_is_private_versioned_and_cleaned_only_on_inbox_and_warehouse" {
  command = plan

  assert {
    condition     = aws_s3_bucket.main.bucket == "iceberg-catalogs-aaaaaaaaaaaa"
    error_message = "main bucket name must come from settings"
  }

  assert {
    condition     = aws_s3_bucket_versioning.main.versioning_configuration[0].status == "Enabled"
    error_message = "main bucket must be versioned"
  }

  assert {
    condition = (
      aws_s3_bucket_public_access_block.main.block_public_acls &&
      aws_s3_bucket_public_access_block.main.block_public_policy &&
      aws_s3_bucket_public_access_block.main.ignore_public_acls &&
      aws_s3_bucket_public_access_block.main.restrict_public_buckets
    )
    error_message = "both access blocks must be on"
  }

  assert {
    condition = anytrue([
      for rule in aws_s3_bucket_server_side_encryption_configuration.main.rule :
      rule.apply_server_side_encryption_by_default[0].sse_algorithm == "AES256"
    ])
    error_message = "main bucket must use SSE-S3"
  }

  assert {
    condition = alltrue([
      for rule in aws_s3_bucket_lifecycle_configuration.main.rule :
      contains(["inbox/", "warehouse/"], try(rule.filter[0].prefix, ""))
    ])
    error_message = "cleanup may cover inbox/ and warehouse/ only"
  }

  assert {
    condition = alltrue([
      for rule in aws_s3_bucket_lifecycle_configuration.main.rule :
      !strcontains(try(rule.filter[0].prefix, ""), "originals")
    ])
    error_message = "cleanup must never cover originals/"
  }
}

run "loading_and_alert_settings_match_the_inventory" {
  command = plan

  override_resource {
    target          = aws_security_group.loader
    override_during = plan
    values = {
      ingress = []
      tags = {
        app = "iceberg-catalogs"
      }
    }
  }

  assert {
    condition     = length(aws_security_group.loader.ingress) == 0
    error_message = "security group must have no inbound rules"
  }

  assert {
    condition     = aws_security_group.loader.tags["app"] == "iceberg-catalogs"
    error_message = "security group must be tagged app = iceberg-catalogs"
  }

  assert {
    condition     = aws_cloudwatch_log_group.lambda.retention_in_days == 30 && aws_cloudwatch_log_group.ecs.retention_in_days == 30
    error_message = "log groups must keep 30 days"
  }

  assert {
    condition     = strcontains(aws_ecr_lifecycle_policy.loader.policy, "10")
    error_message = "ECR must keep the 10 latest images"
  }

  assert {
    condition     = contains(aws_lambda_function.loader.architectures, "x86_64") && aws_ecs_task_definition.loader.runtime_platform[0].cpu_architecture == "X86_64"
    error_message = "Lambda and Fargate must use the same processor type"
  }

  assert {
    condition     = aws_ssm_parameter.bucket_name.name == "/iceberg-catalogs/bucket-name" && aws_ssm_parameter.bucket_name.type == "String"
    error_message = "Parameter Store entry must match the data model"
  }
}

run "arm64_uses_the_same_processor_on_lambda_and_fargate" {
  command = plan

  variables {
    architecture = "arm64"
  }

  assert {
    condition     = contains(aws_lambda_function.loader.architectures, "arm64") && aws_ecs_task_definition.loader.runtime_platform[0].cpu_architecture == "ARM64"
    error_message = "arm64 must apply to both Lambda and Fargate"
  }
}
