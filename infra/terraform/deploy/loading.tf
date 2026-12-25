resource "aws_sqs_queue" "load" {
  name = "iceberg-catalogs-load"
}

resource "aws_sqs_queue" "failed" {
  name = "iceberg-catalogs-load-failed"
}

resource "aws_ecr_repository" "loader" {
  name                 = "iceberg-catalogs-loader"
  image_tag_mutability = "MUTABLE"
}

resource "aws_ecr_lifecycle_policy" "loader" {
  repository = aws_ecr_repository.loader.name
  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Keep the 10 latest images"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = 10
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
}

resource "aws_security_group" "loader" {
  name        = "iceberg-catalogs-loader"
  description = "Fargate loader. No inbound traffic."
  vpc_id      = data.aws_vpc.default.id

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    app = "iceberg-catalogs"
  }
}

resource "aws_ecs_cluster" "loader" {
  name = "iceberg-catalogs"
}

resource "aws_ecs_task_definition" "loader" {
  family                   = "iceberg-catalogs-loader"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "256"
  memory                   = "512"
  execution_role_arn       = aws_iam_role.task_exec.arn
  task_role_arn            = aws_iam_role.loader.arn

  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = local.cpu_architecture
  }

  container_definitions = jsonencode([
    {
      name      = "loader"
      image     = var.loader_image_uri
      essential = true
      # The image starts Lambda's own runtime by default. Fargate runs the file directly.
      entryPoint = ["python", "handler.py"]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.ecs.name
          "awslogs-region"        = var.region
          "awslogs-stream-prefix" = "loader"
        }
      }
    }
  ])
}

resource "aws_lambda_function" "loader" {
  function_name = "iceberg-catalogs-loader"
  role          = aws_iam_role.loader.arn
  package_type  = "Image"
  image_uri     = var.loader_image_uri
  architectures = [var.architecture]
  timeout       = 900
  memory_size   = 1024

  image_config {
    command = ["handler.handler"]
  }

  depends_on = [aws_cloudwatch_log_group.lambda]
}
