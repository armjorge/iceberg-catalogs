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

run "loader_and_task_exec_use_copied_policies_and_the_boundary" {
  command = plan

  assert {
    condition     = aws_iam_role.loader.name == "iceberg-catalogs-loader"
    error_message = "loader role name must match the IAM contract"
  }

  assert {
    condition     = aws_iam_role.task_exec.name == "iceberg-catalogs-task-exec"
    error_message = "task execution role name must match the IAM contract"
  }

  assert {
    condition     = aws_iam_role.loader.permissions_boundary == "arn:aws:iam::123456789012:policy/iceberg-catalogs-boundary"
    error_message = "loader role must carry the boundary"
  }

  assert {
    condition     = aws_iam_role.task_exec.permissions_boundary == "arn:aws:iam::123456789012:policy/iceberg-catalogs-boundary"
    error_message = "task execution role must carry the boundary"
  }

  assert {
    condition     = aws_iam_role_policy.loader.name == "loader" && strcontains(aws_iam_role_policy.loader.policy, "iceberg-catalogs-aaaaaaaaaaaa")
    error_message = "loader permissions must come from the copied policy file"
  }

  assert {
    condition     = aws_iam_role_policy.task_exec.name == "task-exec" && strcontains(aws_iam_role_policy.task_exec.policy, "iceberg-catalogs-loader")
    error_message = "task execution permissions must come from the copied policy file"
  }

  assert {
    condition     = strcontains(aws_iam_role.loader.assume_role_policy, "lambda.amazonaws.com") && strcontains(aws_iam_role.task_exec.assume_role_policy, "ecs-tasks.amazonaws.com")
    error_message = "trust policies must come from the copied files"
  }
}
