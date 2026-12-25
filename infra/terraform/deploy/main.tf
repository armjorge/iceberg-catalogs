data "aws_caller_identity" "current" {}

data "aws_vpc" "default" {
  default = true
}

locals {
  account_id       = data.aws_caller_identity.current.account_id
  ending           = trimprefix(var.state_bucket_name, "iceberg-catalogs-state-")
  boundary_arn     = "arn:aws:iam::${local.account_id}:policy/iceberg-catalogs-boundary"
  cpu_architecture = var.architecture == "arm64" ? "ARM64" : "X86_64"
  loader_trust     = file("${path.module}/policies/loader-trust.json")
  task_exec_trust  = file("${path.module}/policies/task-exec-trust.json")
  loader_permissions = replace(replace(replace(replace(
    file("${path.module}/policies/loader-permissions.json"),
    "<account-id>", local.account_id),
    "<bucket>", var.main_bucket_name),
    "<ending>", local.ending),
  "<region>", var.region)
  task_exec_permissions = replace(replace(replace(replace(
    file("${path.module}/policies/task-exec-permissions.json"),
    "<account-id>", local.account_id),
    "<bucket>", var.main_bucket_name),
    "<ending>", local.ending),
  "<region>", var.region)
}
