resource "aws_ssm_parameter" "bucket_name" {
  name  = "/iceberg-catalogs/bucket-name"
  type  = "String"
  value = var.main_bucket_name

  depends_on = [
    aws_s3_bucket.main,
    aws_s3_bucket_public_access_block.main,
    aws_s3_bucket_ownership_controls.main,
    aws_s3_bucket_versioning.main,
    aws_s3_bucket_server_side_encryption_configuration.main,
    aws_s3_bucket_lifecycle_configuration.main,
    aws_iam_role.loader,
    aws_iam_role_policy.loader,
    aws_iam_role.task_exec,
    aws_iam_role_policy.task_exec,
    aws_sqs_queue.load,
    aws_sqs_queue.failed,
    aws_ecr_repository.loader,
    aws_ecr_lifecycle_policy.loader,
    aws_security_group.loader,
    aws_ecs_cluster.loader,
    aws_ecs_task_definition.loader,
    aws_lambda_function.loader,
    aws_cloudwatch_log_group.lambda,
    aws_cloudwatch_log_group.ecs,
    aws_sns_topic.alerts,
    aws_sns_topic_subscription.email,
    aws_cloudwatch_metric_alarm.load_failed,
    aws_budgets_budget.monthly,
  ]
}
