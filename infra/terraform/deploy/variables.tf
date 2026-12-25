variable "main_bucket_name" {
  type = string
}

variable "state_bucket_name" {
  type = string
}

variable "alert_email" {
  type = string
}

variable "monthly_limit_usd" {
  type = number
}

variable "github_owner" {
  type = string
}

variable "github_repo" {
  type = string
}

variable "github_owner_id" {
  type = string
}

variable "github_repo_id" {
  type = string
}

variable "loader_image_uri" {
  type = string
}

variable "architecture" {
  type    = string
  default = "x86_64"
}

variable "region" {
  type    = string
  default = "us-east-1"
}
