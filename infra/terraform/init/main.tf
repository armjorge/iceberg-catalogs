data "aws_caller_identity" "current" {}

locals {
  account_id = data.aws_caller_identity.current.account_id
  ending     = trimprefix(var.state_bucket_name, "iceberg-catalogs-state-")
  replacements = {
    "<account-id>" = local.account_id
    "<bucket>"     = var.main_bucket_name
    "<ending>"     = local.ending
    "<region>"     = var.region
    "<owner>"      = var.github_owner
    "<repo>"       = var.github_repo
    "<owner-id>"   = var.github_owner_id
    "<repo-id>"    = var.github_repo_id
  }
  deploy_trust = replace(replace(replace(replace(replace(replace(replace(replace(replace(
    file("${path.module}/policies/deploy-trust.json"),
    "<account-id>", local.replacements["<account-id>"]),
    "<bucket>", local.replacements["<bucket>"]),
    "<ending>", local.replacements["<ending>"]),
    "<region>", local.replacements["<region>"]),
    "<owner-id>", local.replacements["<owner-id>"]),
    "<repo-id>", local.replacements["<repo-id>"]),
    "<owner>", local.replacements["<owner>"]),
    "<repo>", local.replacements["<repo>"]),
  "<unused>", "")
  check_trust = replace(replace(replace(replace(replace(replace(replace(replace(
    file("${path.module}/policies/check-trust.json"),
    "<account-id>", local.replacements["<account-id>"]),
    "<bucket>", local.replacements["<bucket>"]),
    "<ending>", local.replacements["<ending>"]),
    "<region>", local.replacements["<region>"]),
    "<owner-id>", local.replacements["<owner-id>"]),
    "<repo-id>", local.replacements["<repo-id>"]),
    "<owner>", local.replacements["<owner>"]),
  "<repo>", local.replacements["<repo>"])
  check_permissions = replace(replace(replace(replace(replace(replace(replace(replace(
    file("${path.module}/policies/check-permissions.json"),
    "<account-id>", local.replacements["<account-id>"]),
    "<bucket>", local.replacements["<bucket>"]),
    "<ending>", local.replacements["<ending>"]),
    "<region>", local.replacements["<region>"]),
    "<owner-id>", local.replacements["<owner-id>"]),
    "<repo-id>", local.replacements["<repo-id>"]),
    "<owner>", local.replacements["<owner>"]),
  "<repo>", local.replacements["<repo>"])
  deploy_permissions = replace(replace(replace(replace(replace(replace(replace(replace(
    file("${path.module}/policies/deploy-permissions.json"),
    "<account-id>", local.replacements["<account-id>"]),
    "<bucket>", local.replacements["<bucket>"]),
    "<ending>", local.replacements["<ending>"]),
    "<region>", local.replacements["<region>"]),
    "<owner-id>", local.replacements["<owner-id>"]),
    "<repo-id>", local.replacements["<repo-id>"]),
    "<owner>", local.replacements["<owner>"]),
  "<repo>", local.replacements["<repo>"])
  boundary = replace(replace(replace(replace(replace(replace(replace(replace(
    file("${path.module}/policies/boundary.json"),
    "<account-id>", local.replacements["<account-id>"]),
    "<bucket>", local.replacements["<bucket>"]),
    "<ending>", local.replacements["<ending>"]),
    "<region>", local.replacements["<region>"]),
    "<owner-id>", local.replacements["<owner-id>"]),
    "<repo-id>", local.replacements["<repo-id>"]),
    "<owner>", local.replacements["<owner>"]),
  "<repo>", local.replacements["<repo>"])
}

resource "aws_s3_bucket" "state" {
  bucket = var.state_bucket_name

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_iam_openid_connect_provider" "github" {
  url             = "https://token.actions.githubusercontent.com"
  client_id_list  = ["sts.amazonaws.com"]
  thumbprint_list = ["6938fd4d98bab03faadb97b34396831e3780aea1"]

  lifecycle {
    prevent_destroy = true
    ignore_changes  = all
  }
}

resource "aws_iam_role" "deploy" {
  name               = "iceberg-catalogs-deploy"
  assume_role_policy = local.deploy_trust
}

resource "aws_iam_role_policy" "deploy" {
  name   = "deploy"
  role   = aws_iam_role.deploy.id
  policy = local.deploy_permissions
}

resource "aws_iam_role" "check" {
  name               = "iceberg-catalogs-check"
  assume_role_policy = local.check_trust
}

resource "aws_iam_role_policy" "check" {
  name   = "check"
  role   = aws_iam_role.check.id
  policy = local.check_permissions
}

resource "aws_iam_policy" "boundary" {
  name   = "iceberg-catalogs-boundary"
  policy = local.boundary
}
