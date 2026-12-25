resource "aws_iam_role" "loader" {
  name                 = "iceberg-catalogs-loader"
  assume_role_policy   = local.loader_trust
  permissions_boundary = local.boundary_arn
}

resource "aws_iam_role_policy" "loader" {
  name   = "loader"
  role   = aws_iam_role.loader.id
  policy = local.loader_permissions
}

resource "aws_iam_role" "task_exec" {
  name                 = "iceberg-catalogs-task-exec"
  assume_role_policy   = local.task_exec_trust
  permissions_boundary = local.boundary_arn
}

resource "aws_iam_role_policy" "task_exec" {
  name   = "task-exec"
  role   = aws_iam_role.task_exec.id
  policy = local.task_exec_permissions
}
