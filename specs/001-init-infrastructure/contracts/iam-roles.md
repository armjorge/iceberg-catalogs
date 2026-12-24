# IAM Contract: Deploy, Check, Loader, and Boundary

Placeholders:

- `<account-id>` is the AWS account number. Never committed to the
  public repo
- `<ending>` is the unique bucket ending
- `<region>` is `us-east-1` (proposed)
- `<owner>`, `<repo>`, `<owner-id>`, `<repo-id>` identify the private
  repo

| Name | Kind | Created by | How the permissions are attached |
| --- | --- | --- | --- |
| `iceberg-catalogs-deploy` | Deploy role | Init | Inline policy |
| `iceberg-catalogs-check` | Check role | Init | Inline policy |
| `iceberg-catalogs-boundary` | Permissions boundary | Init | Managed policy |
| `iceberg-catalogs-loader` | Loader role | Deploy | Inline policy and the boundary |
| `iceberg-catalogs-task-exec` | ECS task execution role | Deploy | Inline policy and the boundary |

## Object names

The permissions work by name, so every object must use these names.

| Object | Name |
| --- | --- |
| Queues | `iceberg-catalogs-load`, `iceberg-catalogs-load-failed` |
| Lambda function, ECR repository, task definition | `iceberg-catalogs-loader` |
| ECS cluster | `iceberg-catalogs` |
| SNS topic | `iceberg-catalogs-alerts` |
| Log groups | `/aws/lambda/iceberg-catalogs-loader`, `/ecs/iceberg-catalogs-loader` |
| Alarm | `iceberg-catalogs-load-failed` |
| Budget | `iceberg-catalogs-monthly` |
| Parameter Store | `/iceberg-catalogs/bucket-name` |
| Security group | Any ID. Carries the tag `app = iceberg-catalogs` from creation |

## Trust policies

### Deploy role

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::<account-id>:oidc-provider/token.actions.githubusercontent.com"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
          "token.actions.githubusercontent.com:sub": "repo:<owner>@<owner-id>/<repo>@<repo-id>:ref:refs/heads/main"
        }
      }
    }
  ]
}
```

### Check role

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::<account-id>:oidc-provider/token.actions.githubusercontent.com"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
          "token.actions.githubusercontent.com:sub": [
            "repo:<owner>@<owner-id>/<repo>@<repo-id>:ref:refs/heads/main",
            "repo:<owner>@<owner-id>/<repo>@<repo-id>:pull_request"
          ]
        }
      }
    }
  ]
}
```

### Loader role

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Service": [
          "lambda.amazonaws.com",
          "ecs-tasks.amazonaws.com"
        ]
      },
      "Action": "sts:AssumeRole"
    }
  ]
}
```

### Task execution role

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Service": "ecs-tasks.amazonaws.com"
      },
      "Action": "sts:AssumeRole"
    }
  ]
}
```

## Check role permissions

Read-only. It can read object settings and both Terraform state files.
It can see file names in the main bucket, because AWS uses the same
permission to confirm that the bucket exists. It can never open a file.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ReadState",
      "Effect": "Allow",
      "Action": "s3:GetObject",
      "Resource": [
        "arn:aws:s3:::iceberg-catalogs-state-<ending>/iceberg-catalogs/init.tfstate",
        "arn:aws:s3:::iceberg-catalogs-state-<ending>/iceberg-catalogs/deploy.tfstate"
      ]
    },
    {
      "Sid": "ReadBucketSettings",
      "Effect": "Allow",
      "Action": [
        "s3:ListBucket",
        "s3:GetBucket*",
        "s3:GetEncryptionConfiguration",
        "s3:GetLifecycleConfiguration",
        "s3:GetReplicationConfiguration",
        "s3:GetAccelerateConfiguration",
        "s3:ListTagsForResource"
      ],
      "Resource": [
        "arn:aws:s3:::iceberg-catalogs-<ending>",
        "arn:aws:s3:::iceberg-catalogs-state-<ending>"
      ]
    },
    {
      "Sid": "ReadAppObjects",
      "Effect": "Allow",
      "Action": [
        "sqs:GetQueueAttributes",
        "sqs:GetQueueUrl",
        "sqs:ListQueueTags",
        "lambda:GetFunction",
        "lambda:GetFunctionConfiguration",
        "lambda:GetFunctionCodeSigningConfig",
        "lambda:ListVersionsByFunction",
        "lambda:ListTags",
        "lambda:GetPolicy",
        "ecs:DescribeClusters",
        "ecs:ListTagsForResource",
        "ecr:DescribeRepositories",
        "ecr:DescribeImages",
        "ecr:ListImages",
        "ecr:GetLifecyclePolicy",
        "ecr:GetRepositoryPolicy",
        "ecr:ListTagsForResource",
        "sns:GetTopicAttributes",
        "sns:GetSubscriptionAttributes",
        "sns:ListSubscriptionsByTopic",
        "sns:ListTagsForResource",
        "logs:ListTagsForResource",
        "cloudwatch:ListTagsForResource",
        "budgets:ViewBudget",
        "budgets:ListTagsForResource",
        "ssm:GetParameter",
        "ssm:GetParameters",
        "ssm:ListTagsForResource"
      ],
      "Resource": [
        "arn:aws:sqs:<region>:<account-id>:iceberg-catalogs-*",
        "arn:aws:lambda:<region>:<account-id>:function:iceberg-catalogs-*",
        "arn:aws:ecs:<region>:<account-id>:cluster/iceberg-catalogs",
        "arn:aws:ecs:<region>:<account-id>:task-definition/iceberg-catalogs-loader:*",
        "arn:aws:ecr:<region>:<account-id>:repository/iceberg-catalogs-*",
        "arn:aws:sns:<region>:<account-id>:iceberg-catalogs-*",
        "arn:aws:logs:<region>:<account-id>:log-group:/aws/lambda/iceberg-catalogs-*",
        "arn:aws:logs:<region>:<account-id>:log-group:/ecs/iceberg-catalogs-*",
        "arn:aws:cloudwatch:<region>:<account-id>:alarm:iceberg-catalogs-*",
        "arn:aws:budgets::<account-id>:budget/iceberg-catalogs-*",
        "arn:aws:ssm:<region>:<account-id>:parameter/iceberg-catalogs/*"
      ]
    },
    {
      "Sid": "ReadWithoutObjectLimits",
      "Effect": "Allow",
      "Action": [
        "ec2:DescribeVpcs",
        "ec2:DescribeVpcAttribute",
        "ec2:DescribeSubnets",
        "ec2:DescribeSecurityGroups",
        "ec2:DescribeSecurityGroupRules",
        "ec2:DescribeNetworkInterfaces",
        "ecs:DescribeTaskDefinition",
        "logs:DescribeLogGroups",
        "cloudwatch:DescribeAlarms",
        "ssm:DescribeParameters",
        "sts:GetCallerIdentity"
      ],
      "Resource": "*"
    },
    {
      "Sid": "ReadAccess",
      "Effect": "Allow",
      "Action": [
        "iam:GetRole",
        "iam:GetRolePolicy",
        "iam:ListRolePolicies",
        "iam:ListAttachedRolePolicies",
        "iam:ListRoleTags",
        "iam:GetPolicy",
        "iam:GetPolicyVersion",
        "iam:ListPolicyVersions",
        "iam:ListPolicyTags",
        "iam:GetOpenIDConnectProvider",
        "iam:ListOpenIDConnectProviderTags"
      ],
      "Resource": [
        "arn:aws:iam::<account-id>:role/iceberg-catalogs-*",
        "arn:aws:iam::<account-id>:policy/iceberg-catalogs-boundary",
        "arn:aws:iam::<account-id>:oidc-provider/token.actions.githubusercontent.com"
      ]
    },
    {
      "Sid": "FindSignInProvider",
      "Effect": "Allow",
      "Action": "iam:ListOpenIDConnectProviders",
      "Resource": "*"
    },
    {
      "Sid": "ConfirmCatalog",
      "Effect": "Allow",
      "Action": "glue:GetDatabases",
      "Resource": [
        "arn:aws:glue:<region>:<account-id>:catalog",
        "arn:aws:glue:<region>:<account-id>:database/*"
      ]
    },
    {
      "Sid": "NeverReadFiles",
      "Effect": "Deny",
      "Action": [
        "s3:GetObject",
        "s3:GetObjectVersion"
      ],
      "Resource": "arn:aws:s3:::iceberg-catalogs-<ending>/*"
    }
  ]
}
```

## Deploy role permissions

- Reads what the check role reads, except the init state and the init
  roles.
- Creates and updates only objects with this app's names.
- Has no permission to delete a bucket, queue, function, repository,
  topic, alarm, or role. A plan that needs one fails and says so.
- Every role it creates must carry the boundary. The boundary condition
  is only on actions that support it. `iam:PassRole` and `iam:TagRole`
  don't, so they have their own statements.
- `ecr:SetRepositoryPolicy` and `ecr:GetRepositoryPolicy` are required
  by Lambda to create a function from an image.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "DeployState",
      "Effect": "Allow",
      "Action": [
        "s3:GetObject",
        "s3:PutObject"
      ],
      "Resource": [
        "arn:aws:s3:::iceberg-catalogs-state-<ending>/iceberg-catalogs/deploy.tfstate",
        "arn:aws:s3:::iceberg-catalogs-state-<ending>/iceberg-catalogs/deploy.tfstate.tflock"
      ]
    },
    {
      "Sid": "ReleaseStateLock",
      "Effect": "Allow",
      "Action": "s3:DeleteObject",
      "Resource": "arn:aws:s3:::iceberg-catalogs-state-<ending>/iceberg-catalogs/deploy.tfstate.tflock"
    },
    {
      "Sid": "ReadBucketSettings",
      "Effect": "Allow",
      "Action": [
        "s3:ListBucket",
        "s3:GetBucket*",
        "s3:GetEncryptionConfiguration",
        "s3:GetLifecycleConfiguration",
        "s3:GetReplicationConfiguration",
        "s3:GetAccelerateConfiguration",
        "s3:ListTagsForResource"
      ],
      "Resource": [
        "arn:aws:s3:::iceberg-catalogs-<ending>",
        "arn:aws:s3:::iceberg-catalogs-state-<ending>"
      ]
    },
    {
      "Sid": "ReadAppObjects",
      "Effect": "Allow",
      "Action": [
        "sqs:GetQueueAttributes",
        "sqs:GetQueueUrl",
        "sqs:ListQueueTags",
        "lambda:GetFunction",
        "lambda:GetFunctionConfiguration",
        "lambda:GetFunctionCodeSigningConfig",
        "lambda:ListVersionsByFunction",
        "lambda:ListTags",
        "lambda:GetPolicy",
        "ecs:DescribeClusters",
        "ecs:ListTagsForResource",
        "ecr:DescribeRepositories",
        "ecr:DescribeImages",
        "ecr:ListImages",
        "ecr:GetLifecyclePolicy",
        "ecr:GetRepositoryPolicy",
        "ecr:ListTagsForResource",
        "sns:GetTopicAttributes",
        "sns:GetSubscriptionAttributes",
        "sns:ListSubscriptionsByTopic",
        "sns:ListTagsForResource",
        "logs:ListTagsForResource",
        "cloudwatch:ListTagsForResource",
        "budgets:ViewBudget",
        "budgets:ListTagsForResource",
        "ssm:GetParameter",
        "ssm:GetParameters",
        "ssm:ListTagsForResource"
      ],
      "Resource": [
        "arn:aws:sqs:<region>:<account-id>:iceberg-catalogs-*",
        "arn:aws:lambda:<region>:<account-id>:function:iceberg-catalogs-*",
        "arn:aws:ecs:<region>:<account-id>:cluster/iceberg-catalogs",
        "arn:aws:ecs:<region>:<account-id>:task-definition/iceberg-catalogs-loader:*",
        "arn:aws:ecr:<region>:<account-id>:repository/iceberg-catalogs-*",
        "arn:aws:sns:<region>:<account-id>:iceberg-catalogs-*",
        "arn:aws:logs:<region>:<account-id>:log-group:/aws/lambda/iceberg-catalogs-*",
        "arn:aws:logs:<region>:<account-id>:log-group:/ecs/iceberg-catalogs-*",
        "arn:aws:cloudwatch:<region>:<account-id>:alarm:iceberg-catalogs-*",
        "arn:aws:budgets::<account-id>:budget/iceberg-catalogs-*",
        "arn:aws:ssm:<region>:<account-id>:parameter/iceberg-catalogs/*"
      ]
    },
    {
      "Sid": "ReadWithoutObjectLimits",
      "Effect": "Allow",
      "Action": [
        "ec2:DescribeVpcs",
        "ec2:DescribeVpcAttribute",
        "ec2:DescribeSubnets",
        "ec2:DescribeSecurityGroups",
        "ec2:DescribeSecurityGroupRules",
        "ec2:DescribeNetworkInterfaces",
        "ecs:DescribeTaskDefinition",
        "logs:DescribeLogGroups",
        "cloudwatch:DescribeAlarms",
        "ssm:DescribeParameters",
        "sts:GetCallerIdentity"
      ],
      "Resource": "*"
    },
    {
      "Sid": "MainBucket",
      "Effect": "Allow",
      "Action": [
        "s3:CreateBucket",
        "s3:PutBucketVersioning",
        "s3:PutEncryptionConfiguration",
        "s3:PutBucketPublicAccessBlock",
        "s3:PutBucketOwnershipControls",
        "s3:PutLifecycleConfiguration",
        "s3:PutBucketTagging",
        "s3:TagResource"
      ],
      "Resource": "arn:aws:s3:::iceberg-catalogs-<ending>"
    },
    {
      "Sid": "AppObjects",
      "Effect": "Allow",
      "Action": [
        "sqs:CreateQueue",
        "sqs:SetQueueAttributes",
        "sqs:TagQueue",
        "lambda:CreateFunction",
        "lambda:UpdateFunctionCode",
        "lambda:UpdateFunctionConfiguration",
        "lambda:TagResource",
        "ecs:CreateCluster",
        "ecs:RegisterTaskDefinition",
        "ecs:TagResource",
        "ecr:CreateRepository",
        "ecr:PutLifecyclePolicy",
        "ecr:SetRepositoryPolicy",
        "ecr:TagResource",
        "ecr:BatchCheckLayerAvailability",
        "ecr:GetDownloadUrlForLayer",
        "ecr:BatchGetImage",
        "ecr:InitiateLayerUpload",
        "ecr:UploadLayerPart",
        "ecr:CompleteLayerUpload",
        "ecr:PutImage",
        "sns:CreateTopic",
        "sns:SetTopicAttributes",
        "sns:Subscribe",
        "sns:TagResource",
        "logs:CreateLogGroup",
        "logs:PutRetentionPolicy",
        "logs:TagResource",
        "cloudwatch:PutMetricAlarm",
        "cloudwatch:TagResource",
        "budgets:ModifyBudget",
        "budgets:TagResource",
        "ssm:PutParameter",
        "ssm:AddTagsToResource"
      ],
      "Resource": [
        "arn:aws:sqs:<region>:<account-id>:iceberg-catalogs-*",
        "arn:aws:lambda:<region>:<account-id>:function:iceberg-catalogs-*",
        "arn:aws:ecs:<region>:<account-id>:cluster/iceberg-catalogs",
        "arn:aws:ecs:<region>:<account-id>:task-definition/iceberg-catalogs-loader:*",
        "arn:aws:ecr:<region>:<account-id>:repository/iceberg-catalogs-*",
        "arn:aws:sns:<region>:<account-id>:iceberg-catalogs-*",
        "arn:aws:logs:<region>:<account-id>:log-group:/aws/lambda/iceberg-catalogs-*",
        "arn:aws:logs:<region>:<account-id>:log-group:/ecs/iceberg-catalogs-*",
        "arn:aws:cloudwatch:<region>:<account-id>:alarm:iceberg-catalogs-*",
        "arn:aws:budgets::<account-id>:budget/iceberg-catalogs-*",
        "arn:aws:ssm:<region>:<account-id>:parameter/iceberg-catalogs/*"
      ]
    },
    {
      "Sid": "NoObjectLimits",
      "Effect": "Allow",
      "Action": [
        "ecr:GetAuthorizationToken",
        "ecs:DeregisterTaskDefinition"
      ],
      "Resource": "*"
    },
    {
      "Sid": "CreateTaggedSecurityGroup",
      "Effect": "Allow",
      "Action": "ec2:CreateSecurityGroup",
      "Resource": "arn:aws:ec2:<region>:<account-id>:security-group/*",
      "Condition": {
        "StringEquals": {
          "aws:RequestTag/app": "iceberg-catalogs"
        }
      }
    },
    {
      "Sid": "CreateSecurityGroupInVpc",
      "Effect": "Allow",
      "Action": "ec2:CreateSecurityGroup",
      "Resource": "arn:aws:ec2:<region>:<account-id>:vpc/*"
    },
    {
      "Sid": "TagNewSecurityGroup",
      "Effect": "Allow",
      "Action": "ec2:CreateTags",
      "Resource": "arn:aws:ec2:<region>:<account-id>:security-group/*",
      "Condition": {
        "StringEquals": {
          "ec2:CreateAction": "CreateSecurityGroup",
          "aws:RequestTag/app": "iceberg-catalogs"
        }
      }
    },
    {
      "Sid": "OutboundRules",
      "Effect": "Allow",
      "Action": [
        "ec2:AuthorizeSecurityGroupEgress",
        "ec2:RevokeSecurityGroupEgress"
      ],
      "Resource": "arn:aws:ec2:<region>:<account-id>:security-group/*",
      "Condition": {
        "StringEquals": {
          "aws:ResourceTag/app": "iceberg-catalogs"
        }
      }
    },
    {
      "Sid": "RolesWithBoundary",
      "Effect": "Allow",
      "Action": [
        "iam:CreateRole",
        "iam:PutRolePolicy",
        "iam:DeleteRolePolicy",
        "iam:PutRolePermissionsBoundary",
        "iam:UpdateAssumeRolePolicy"
      ],
      "Resource": [
        "arn:aws:iam::<account-id>:role/iceberg-catalogs-loader",
        "arn:aws:iam::<account-id>:role/iceberg-catalogs-task-exec"
      ],
      "Condition": {
        "StringEquals": {
          "iam:PermissionsBoundary": "arn:aws:iam::<account-id>:policy/iceberg-catalogs-boundary"
        }
      }
    },
    {
      "Sid": "ReadAndTagRoles",
      "Effect": "Allow",
      "Action": [
        "iam:GetRole",
        "iam:GetRolePolicy",
        "iam:ListRolePolicies",
        "iam:ListAttachedRolePolicies",
        "iam:ListRoleTags",
        "iam:TagRole"
      ],
      "Resource": [
        "arn:aws:iam::<account-id>:role/iceberg-catalogs-loader",
        "arn:aws:iam::<account-id>:role/iceberg-catalogs-task-exec"
      ]
    },
    {
      "Sid": "PassRoles",
      "Effect": "Allow",
      "Action": "iam:PassRole",
      "Resource": [
        "arn:aws:iam::<account-id>:role/iceberg-catalogs-loader",
        "arn:aws:iam::<account-id>:role/iceberg-catalogs-task-exec"
      ],
      "Condition": {
        "StringEquals": {
          "iam:PassedToService": [
            "lambda.amazonaws.com",
            "ecs-tasks.amazonaws.com"
          ]
        }
      }
    },
    {
      "Sid": "FirstEcsUse",
      "Effect": "Allow",
      "Action": "iam:CreateServiceLinkedRole",
      "Resource": "arn:aws:iam::<account-id>:role/aws-service-role/ecs.amazonaws.com/*",
      "Condition": {
        "StringEquals": {
          "iam:AWSServiceName": "ecs.amazonaws.com"
        }
      }
    },
    {
      "Sid": "NeverChangeSignInAccess",
      "Effect": "Deny",
      "Action": [
        "iam:Add*",
        "iam:Attach*",
        "iam:Create*",
        "iam:Delete*",
        "iam:Detach*",
        "iam:Put*",
        "iam:Remove*",
        "iam:Set*",
        "iam:Tag*",
        "iam:Untag*",
        "iam:Update*"
      ],
      "Resource": [
        "arn:aws:iam::<account-id>:role/iceberg-catalogs-deploy",
        "arn:aws:iam::<account-id>:role/iceberg-catalogs-check",
        "arn:aws:iam::<account-id>:policy/iceberg-catalogs-boundary",
        "arn:aws:iam::<account-id>:oidc-provider/token.actions.githubusercontent.com"
      ]
    },
    {
      "Sid": "NeverDropBoundary",
      "Effect": "Deny",
      "Action": "iam:DeleteRolePermissionsBoundary",
      "Resource": "*"
    },
    {
      "Sid": "NeverDeleteBuckets",
      "Effect": "Deny",
      "Action": "s3:DeleteBucket",
      "Resource": [
        "arn:aws:s3:::iceberg-catalogs-<ending>",
        "arn:aws:s3:::iceberg-catalogs-state-<ending>"
      ]
    },
    {
      "Sid": "NeverTouchFiles",
      "Effect": "Deny",
      "Action": [
        "s3:GetObject",
        "s3:PutObject",
        "s3:DeleteObject",
        "s3:DeleteObjectVersion"
      ],
      "Resource": "arn:aws:s3:::iceberg-catalogs-<ending>/*"
    }
  ]
}
```

## Loader role permissions

It reads all four areas, because adding rows to an Iceberg table starts
by reading the table's current metadata in `warehouse/`, and
reprocessing starts from `originals/`. It deletes only from `inbox/`.

Glue databases carry names chosen by the user, so the Glue permission
covers every database in this account and Region. It can't delete a
database or a table.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ListFiles",
      "Effect": "Allow",
      "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::iceberg-catalogs-<ending>"
    },
    {
      "Sid": "ReadFiles",
      "Effect": "Allow",
      "Action": [
        "s3:GetObject",
        "s3:GetObjectVersion"
      ],
      "Resource": [
        "arn:aws:s3:::iceberg-catalogs-<ending>/inbox/*",
        "arn:aws:s3:::iceberg-catalogs-<ending>/rules/*",
        "arn:aws:s3:::iceberg-catalogs-<ending>/originals/*",
        "arn:aws:s3:::iceberg-catalogs-<ending>/warehouse/*"
      ]
    },
    {
      "Sid": "WriteOriginalsAndTables",
      "Effect": "Allow",
      "Action": [
        "s3:PutObject",
        "s3:AbortMultipartUpload"
      ],
      "Resource": [
        "arn:aws:s3:::iceberg-catalogs-<ending>/originals/*",
        "arn:aws:s3:::iceberg-catalogs-<ending>/warehouse/*"
      ]
    },
    {
      "Sid": "DeleteFromInboxOnly",
      "Effect": "Allow",
      "Action": "s3:DeleteObject",
      "Resource": "arn:aws:s3:::iceberg-catalogs-<ending>/inbox/*"
    },
    {
      "Sid": "NeverDeleteOriginals",
      "Effect": "Deny",
      "Action": [
        "s3:DeleteObject",
        "s3:DeleteObjectVersion"
      ],
      "Resource": "arn:aws:s3:::iceberg-catalogs-<ending>/originals/*"
    },
    {
      "Sid": "ReadQueue",
      "Effect": "Allow",
      "Action": [
        "sqs:ReceiveMessage",
        "sqs:DeleteMessage",
        "sqs:GetQueueAttributes",
        "sqs:GetQueueUrl",
        "sqs:ChangeMessageVisibility"
      ],
      "Resource": "arn:aws:sqs:<region>:<account-id>:iceberg-catalogs-load"
    },
    {
      "Sid": "UpdateCatalog",
      "Effect": "Allow",
      "Action": [
        "glue:GetDatabase",
        "glue:GetTable",
        "glue:GetTables",
        "glue:CreateTable",
        "glue:UpdateTable"
      ],
      "Resource": [
        "arn:aws:glue:<region>:<account-id>:catalog",
        "arn:aws:glue:<region>:<account-id>:database/*",
        "arn:aws:glue:<region>:<account-id>:table/*/*"
      ]
    },
    {
      "Sid": "WriteLogs",
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogStream",
        "logs:PutLogEvents"
      ],
      "Resource": [
        "arn:aws:logs:<region>:<account-id>:log-group:/aws/lambda/iceberg-catalogs-loader:log-stream:*",
        "arn:aws:logs:<region>:<account-id>:log-group:/ecs/iceberg-catalogs-loader:log-stream:*"
      ]
    },
    {
      "Sid": "SendAlerts",
      "Effect": "Allow",
      "Action": "sns:Publish",
      "Resource": "arn:aws:sns:<region>:<account-id>:iceberg-catalogs-alerts"
    },
    {
      "Sid": "StartLargeLoad",
      "Effect": "Allow",
      "Action": "ecs:RunTask",
      "Resource": "arn:aws:ecs:<region>:<account-id>:task-definition/iceberg-catalogs-loader:*",
      "Condition": {
        "ArnEquals": {
          "ecs:cluster": "arn:aws:ecs:<region>:<account-id>:cluster/iceberg-catalogs"
        }
      }
    },
    {
      "Sid": "WatchLargeLoad",
      "Effect": "Allow",
      "Action": "ecs:DescribeTasks",
      "Resource": "arn:aws:ecs:<region>:<account-id>:task/iceberg-catalogs/*"
    },
    {
      "Sid": "PassLoadRoles",
      "Effect": "Allow",
      "Action": "iam:PassRole",
      "Resource": [
        "arn:aws:iam::<account-id>:role/iceberg-catalogs-loader",
        "arn:aws:iam::<account-id>:role/iceberg-catalogs-task-exec"
      ],
      "Condition": {
        "StringEquals": {
          "iam:PassedToService": "ecs-tasks.amazonaws.com"
        }
      }
    }
  ]
}
```

## Task execution role permissions

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "SignInToImageStore",
      "Effect": "Allow",
      "Action": "ecr:GetAuthorizationToken",
      "Resource": "*"
    },
    {
      "Sid": "PullImage",
      "Effect": "Allow",
      "Action": [
        "ecr:BatchCheckLayerAvailability",
        "ecr:GetDownloadUrlForLayer",
        "ecr:BatchGetImage"
      ],
      "Resource": "arn:aws:ecr:<region>:<account-id>:repository/iceberg-catalogs-loader"
    },
    {
      "Sid": "WriteLogs",
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogStream",
        "logs:PutLogEvents"
      ],
      "Resource": "arn:aws:logs:<region>:<account-id>:log-group:/ecs/iceberg-catalogs-loader:log-stream:*"
    }
  ]
}
```

## Permissions boundary

The most that any role created by the deploy role can do. It equals the
loader permissions plus the image download, limited to the same names.
Even if someone changed the loader policy in a pull request, the role
could not reach another app's objects or delete from `originals/`.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ListFiles",
      "Effect": "Allow",
      "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::iceberg-catalogs-<ending>"
    },
    {
      "Sid": "ReadFiles",
      "Effect": "Allow",
      "Action": [
        "s3:GetObject",
        "s3:GetObjectVersion"
      ],
      "Resource": [
        "arn:aws:s3:::iceberg-catalogs-<ending>/inbox/*",
        "arn:aws:s3:::iceberg-catalogs-<ending>/rules/*",
        "arn:aws:s3:::iceberg-catalogs-<ending>/originals/*",
        "arn:aws:s3:::iceberg-catalogs-<ending>/warehouse/*"
      ]
    },
    {
      "Sid": "WriteOriginalsAndTables",
      "Effect": "Allow",
      "Action": [
        "s3:PutObject",
        "s3:AbortMultipartUpload"
      ],
      "Resource": [
        "arn:aws:s3:::iceberg-catalogs-<ending>/originals/*",
        "arn:aws:s3:::iceberg-catalogs-<ending>/warehouse/*"
      ]
    },
    {
      "Sid": "DeleteFromInboxOnly",
      "Effect": "Allow",
      "Action": "s3:DeleteObject",
      "Resource": "arn:aws:s3:::iceberg-catalogs-<ending>/inbox/*"
    },
    {
      "Sid": "NeverDeleteOriginals",
      "Effect": "Deny",
      "Action": [
        "s3:DeleteObject",
        "s3:DeleteObjectVersion"
      ],
      "Resource": "arn:aws:s3:::iceberg-catalogs-<ending>/originals/*"
    },
    {
      "Sid": "ReadQueue",
      "Effect": "Allow",
      "Action": [
        "sqs:ReceiveMessage",
        "sqs:DeleteMessage",
        "sqs:GetQueueAttributes",
        "sqs:GetQueueUrl",
        "sqs:ChangeMessageVisibility"
      ],
      "Resource": "arn:aws:sqs:<region>:<account-id>:iceberg-catalogs-load"
    },
    {
      "Sid": "UpdateCatalog",
      "Effect": "Allow",
      "Action": [
        "glue:GetDatabase",
        "glue:GetTable",
        "glue:GetTables",
        "glue:CreateTable",
        "glue:UpdateTable"
      ],
      "Resource": [
        "arn:aws:glue:<region>:<account-id>:catalog",
        "arn:aws:glue:<region>:<account-id>:database/*",
        "arn:aws:glue:<region>:<account-id>:table/*/*"
      ]
    },
    {
      "Sid": "WriteLogs",
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogStream",
        "logs:PutLogEvents"
      ],
      "Resource": [
        "arn:aws:logs:<region>:<account-id>:log-group:/aws/lambda/iceberg-catalogs-loader:log-stream:*",
        "arn:aws:logs:<region>:<account-id>:log-group:/ecs/iceberg-catalogs-loader:log-stream:*"
      ]
    },
    {
      "Sid": "SendAlerts",
      "Effect": "Allow",
      "Action": "sns:Publish",
      "Resource": "arn:aws:sns:<region>:<account-id>:iceberg-catalogs-alerts"
    },
    {
      "Sid": "StartLargeLoad",
      "Effect": "Allow",
      "Action": "ecs:RunTask",
      "Resource": "arn:aws:ecs:<region>:<account-id>:task-definition/iceberg-catalogs-loader:*",
      "Condition": {
        "ArnEquals": {
          "ecs:cluster": "arn:aws:ecs:<region>:<account-id>:cluster/iceberg-catalogs"
        }
      }
    },
    {
      "Sid": "WatchLargeLoad",
      "Effect": "Allow",
      "Action": "ecs:DescribeTasks",
      "Resource": "arn:aws:ecs:<region>:<account-id>:task/iceberg-catalogs/*"
    },
    {
      "Sid": "PassLoadRoles",
      "Effect": "Allow",
      "Action": "iam:PassRole",
      "Resource": [
        "arn:aws:iam::<account-id>:role/iceberg-catalogs-loader",
        "arn:aws:iam::<account-id>:role/iceberg-catalogs-task-exec"
      ],
      "Condition": {
        "StringEquals": {
          "iam:PassedToService": "ecs-tasks.amazonaws.com"
        }
      }
    },
    {
      "Sid": "SignInToImageStore",
      "Effect": "Allow",
      "Action": "ecr:GetAuthorizationToken",
      "Resource": "*"
    },
    {
      "Sid": "PullImage",
      "Effect": "Allow",
      "Action": [
        "ecr:BatchCheckLayerAvailability",
        "ecr:GetDownloadUrlForLayer",
        "ecr:BatchGetImage"
      ],
      "Resource": "arn:aws:ecr:<region>:<account-id>:repository/iceberg-catalogs-loader"
    }
  ]
}
```

## Changing these permissions later

Later features need more permissions. The deploy role can't give them to
itself. After such a release, `catalog init` shows the permission change
and applies it after a yes. See [cli-init.md](./cli-init.md).

## Required tests, without an AWS account

- Every action exists in AWS's public service reference,
  `https://servicereference.us-east-1.amazonaws.com/`.
- Every condition key is supported by each action in its statement.
- Each action that supports resource limits has a matching resource.
- The boundary has at most 6,144 characters and each role's inline
  policy at most 10,240, without spaces.
- The boundary allows every loader and task execution permission.

These tests can't show a missing permission. The first live check and
deploy confirm that.

## Init caller

The operator's `aws login` identity creates the state bucket, OIDC
provider, deploy role, check role, and boundary. Those permissions are
not granted to the deploy role or the check role.
