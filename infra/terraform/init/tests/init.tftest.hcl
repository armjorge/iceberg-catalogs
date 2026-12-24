mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "123456789012"
    }
  }
}

variables {
  main_bucket_name  = "iceberg-catalogs-aaaaaaaaaaaa"
  state_bucket_name = "iceberg-catalogs-state-aaaaaaaaaaaa"
  github_owner      = "example"
  github_repo       = "live"
  github_owner_id   = "11"
  github_repo_id    = "22"
}

run "init_creates_only_sign_in_objects" {
  command = plan

  assert {
    condition     = aws_s3_bucket.state.bucket == "iceberg-catalogs-state-aaaaaaaaaaaa"
    error_message = "state bucket name must be the derived name"
  }

  assert {
    condition     = aws_iam_role.deploy.name == "iceberg-catalogs-deploy"
    error_message = "deploy role name must match the IAM contract"
  }

  assert {
    condition     = aws_iam_role.check.name == "iceberg-catalogs-check"
    error_message = "check role name must match the IAM contract"
  }

  assert {
    condition     = aws_iam_policy.boundary.name == "iceberg-catalogs-boundary"
    error_message = "boundary name must match the IAM contract"
  }
}
