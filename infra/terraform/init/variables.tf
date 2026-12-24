variable "main_bucket_name" {
  type = string
}

variable "state_bucket_name" {
  type = string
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

variable "region" {
  type    = string
  default = "us-east-1"
}
