mock_provider "aws" {}

variables {
  main_bucket_name  = "iceberg-catalogs-aaaaaaaaaaaa"
  state_bucket_name = "iceberg-catalogs-state-aaaaaaaaaaaa"
  alert_email       = "alerts@example.com"
  monthly_limit_usd = 10
  github_owner      = "example"
  github_repo       = "live"
  github_owner_id   = "11"
  github_repo_id    = "22"
  loader_image_uri  = "example.invalid/iceberg-catalogs-loader:v0"
}

run "deploy_folder_validates" {
  command = plan
}
