variable "platform_runtime_enabled" {
  description = "Keep runtime present independently of daily capacity. False selects a reviewed retained-foundation cold stop; destruction protections still block deletion."
  type        = bool
  default     = true
  nullable    = false
}

variable "gke_capacity_mode" {
  description = "Explicit managed-pool capacity: running (one node per pool) or paused (zero). Null preserves historical adoption only; separate-pool roots require an explicit mode in private inputs."
  type        = string
  default     = null

  validation {
    condition     = var.gke_capacity_mode == null ? true : contains(["running", "paused"], var.gke_capacity_mode)
    error_message = "gke_capacity_mode must be running or paused."
  }
}

locals {
  gke_managed_pool_node_count = var.gke_capacity_mode == "paused" ? 0 : 1
}

variable "gke_shop_node_machine_type" {
  description = "Reviewed workload-pool sizing. The default preserves existing nodes; the six-vCPU profile requires a separately approved maintenance plan and quota review. Pool counts, requests and reserves are unchanged."
  type        = string
  default     = "e2-standard-4"

  validation {
    condition     = contains(["e2-standard-4", "e2-custom-6-16384"], var.gke_shop_node_machine_type)
    error_message = "gke_shop_node_machine_type must be e2-standard-4 or e2-custom-6-16384."
  }
}
