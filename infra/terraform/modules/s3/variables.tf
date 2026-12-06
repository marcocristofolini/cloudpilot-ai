variable "name" {
  description = "Globally unique bucket name."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$", var.name))
    error_message = "name must be a valid S3 bucket name (3-63 chars, lowercase)."
  }
}

variable "versioning" {
  description = "Keep object versions."
  type        = bool
  default     = true
}

variable "encryption" {
  description = "Server-side encryption algorithm: AES256 (SSE-S3) or aws:kms (AWS managed key)."
  type        = string
  default     = "AES256"

  validation {
    condition     = contains(["AES256", "aws:kms"], var.encryption)
    error_message = "encryption must be AES256 or aws:kms."
  }
}

variable "lifecycle_expiration_days" {
  description = "Expire current objects after N days. null keeps them indefinitely."
  type        = number
  default     = null

  validation {
    condition     = var.lifecycle_expiration_days == null || (var.lifecycle_expiration_days >= 1 && var.lifecycle_expiration_days <= 3650)
    error_message = "lifecycle_expiration_days must be null or between 1 and 3650."
  }
}

variable "noncurrent_version_expiration_days" {
  description = "Expire noncurrent versions after N days (only applies when versioning is on)."
  type        = number
  default     = 90

  validation {
    condition     = var.noncurrent_version_expiration_days >= 1 && var.noncurrent_version_expiration_days <= 3650
    error_message = "noncurrent_version_expiration_days must be between 1 and 3650."
  }
}

variable "tags" {
  description = "Resource tags. team, application, environment and cost_center are mandatory."
  type        = map(string)

  validation {
    condition = alltrue([
      for k in ["team", "application", "environment", "cost_center"] :
      contains(keys(var.tags), k) && var.tags[k] != ""
    ])
    error_message = "tags must include non-empty team, application, environment and cost_center."
  }
}
