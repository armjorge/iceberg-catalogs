terraform {
  backend "s3" {
    key          = "iceberg-catalogs/deploy.tfstate"
    region       = "us-east-1"
    use_lockfile = true
  }
}
