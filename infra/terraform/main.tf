# Which tool versions we use, which account we build in, and what everything is called.
terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }
}

variable "name" {
  description = "Every name starts with this word, so this copy can stand beside the one built by hand."
  type        = string
  default     = "claims2"

  validation {
    condition     = can(regex("^[a-z][a-z0-9]{2,15}$", var.name))
    error_message = "Use 3 to 16 small letters or digits, starting with a letter."
  }
}

provider "aws" {
  region  = "us-east-1"
  profile = "claims" # the sign-in made by "aws login --profile claims"

  default_tags {
    tags = { project = "claims-intake-desk", made-with = "terraform" }
  }
}

data "aws_caller_identity" "me" {}

locals {
  region  = "us-east-1"
  account = data.aws_caller_identity.me.account_id

  # Only the name of the Claude key. Its value must never be read here, because Terraform would write it down.
  key_name = "/claims/anthropic-key"
}
