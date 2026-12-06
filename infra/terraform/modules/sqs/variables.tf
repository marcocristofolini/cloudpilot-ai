variable "name" {
  description = "Base name of the queue. The dead-letter queue is named <name>-dlq."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{1,62}$", var.name))
    error_message = "name must be 2-63 chars: lowercase letters, digits and hyphens."
  }
}

variable "message_retention_days" {
  description = "How long messages stay in the main queue."
  type        = number
  default     = 4

  validation {
    condition     = var.message_retention_days >= 1 && var.message_retention_days <= 14
    error_message = "message_retention_days must be between 1 and 14."
  }
}

variable "dlq_retention_days" {
  description = "How long messages stay in the dead-letter queue. Keep >= the main queue retention."
  type        = number
  default     = 14

  validation {
    condition     = var.dlq_retention_days >= 1 && var.dlq_retention_days <= 14
    error_message = "dlq_retention_days must be between 1 and 14."
  }
}

variable "visibility_timeout_seconds" {
  description = "Visibility timeout of the main queue."
  type        = number
  default     = 30

  validation {
    condition     = var.visibility_timeout_seconds >= 0 && var.visibility_timeout_seconds <= 43200
    error_message = "visibility_timeout_seconds must be between 0 and 43200."
  }
}

variable "max_receive_count" {
  description = "Receives before a message is moved to the dead-letter queue."
  type        = number
  default     = 5

  validation {
    condition     = var.max_receive_count >= 1 && var.max_receive_count <= 100
    error_message = "max_receive_count must be between 1 and 100."
  }
}

variable "alarm_backlog_threshold" {
  description = "Visible-message count that triggers the backlog alarm."
  type        = number
  default     = 1000

  validation {
    condition     = var.alarm_backlog_threshold >= 1
    error_message = "alarm_backlog_threshold must be >= 1."
  }
}

variable "alarm_actions" {
  description = "ARNs notified by the alarms (for example an SNS topic)."
  type        = list(string)
  default     = []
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
