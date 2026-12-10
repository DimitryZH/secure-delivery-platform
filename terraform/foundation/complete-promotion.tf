variable "complete_promotion_enabled" {
  description = "Opt-in reviewed Stage/Prod demonstration targets and namespace-scoped telemetry. No deployment or approval is performed by Terraform."
  type        = bool
  default     = false
}

variable "complete_unified_ownership_enabled" {
  description = "Suspend new catalog-dev operations before reviewed complete-shop Dev ownership takeover. Historical releases are retained."
  type        = bool
  default     = false
}

locals {
  complete_internal_environments = var.complete_promotion_enabled ? toset(["stage", "prod"]) : toset([])
}

# One shared internal demonstration node; do not replace/resize the accepted Dev
# pool. The existing manual capacity mode pauses/resumes this pool as well.
resource "google_container_node_pool" "complete_internal" {
  count      = var.complete_promotion_enabled && var.platform_runtime_enabled ? 1 : 0
  project    = var.project_id
  location   = var.gke_location
  cluster    = google_container_cluster.platform[0].name
  name       = "shop-internal-capacity"
  node_count = local.gke_managed_pool_node_count
  upgrade_settings {
    max_surge       = 1
    max_unavailable = 0
  }
  node_config {
    machine_type    = "e2-standard-4"
    disk_size_gb    = 50
    disk_type       = "pd-standard"
    service_account = google_service_account.node.email
    oauth_scopes    = ["https://www.googleapis.com/auth/cloud-platform"]
    workload_metadata_config {
      mode = "GKE_METADATA"
    }
    labels = { "delivery-capacity" = "complete-shop-internal" }
  }
  management {
    auto_repair  = true
    auto_upgrade = true
  }
  lifecycle {
    prevent_destroy = true
    precondition {
      condition     = var.gke_capacity_mode != null && var.gke_create_separate_default_pool
      error_message = "Internal promotion capacity requires the explicit manual capacity mode and separate existing pools."
    }
  }
}

# Keep catalog-dev and its historical release snapshots unchanged.
resource "google_clouddeploy_delivery_pipeline" "complete_shop" {
  count       = var.complete_promotion_enabled ? 1 : 0
  project     = var.project_id
  location    = var.region
  name        = "complete-shop"
  description = "Same immutable complete release: accepted Dev, approved internal Stage, approved internal Prod."
  serial_pipeline {
    stages {
      target_id = google_clouddeploy_target.environment["dev"].name
      profiles  = ["dev"]
    }
    stages {
      target_id = google_clouddeploy_target.environment["stage"].name
      profiles  = ["stage"]
    }
    stages {
      target_id = google_clouddeploy_target.environment["prod"].name
      profiles  = ["prod"]
    }
  }
}

# Reuse existing exporter roles; only these two exact KSAs gain the binding.
resource "google_service_account_iam_member" "complete_promotion_collector" {
  for_each           = local.complete_internal_environments
  service_account_id = google_service_account.catalog_telemetry.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "serviceAccount:${var.project_id}.svc.id.goog[${each.key}/catalog-collector]"
  depends_on         = [google_container_cluster.platform]
}

resource "google_logging_project_exclusion" "complete_promotion_stdout" {
  for_each    = local.complete_internal_environments
  project     = var.project_id
  name        = "complete-shop-${each.key}-stdout-owned-by-collector"
  description = "Only ${each.key} complete-workload stdout is exported by its namespace-scoped Collector."
  filter      = <<-FILTER
    resource.type="k8s_container"
    resource.labels.cluster_name="${var.gke_cluster_name}"
    resource.labels.namespace_name="${each.key}"
    resource.labels.container_name=("catalog" OR "server" OR "redis")
    labels."k8s-pod/app"=("productcatalogservice" OR "adservice" OR "cartservice" OR "checkoutservice" OR "currencyservice" OR "emailservice" OR "frontend" OR "paymentservice" OR "recommendationservice" OR "shippingservice" OR "redis-cart")
    log_id("stdout")
  FILTER
}

# Same metrics, project and query templates; no new external synthetic function,
# public endpoint, alert destination, API or scheduled traffic.
resource "google_monitoring_dashboard" "complete_promotion" {
  for_each = local.complete_internal_environments
  project  = var.project_id
  dashboard_json = replace(templatefile("${path.module}/../../monitoring/dashboards/online-shop-dev/dashboard.json.tftpl", {
    queries = {
      for name in ["request-rate", "error-rate", "p95-latency", "observed-availability", "available-replicas", "desired-replicas"] :
      name => replace(replace(trimspace(templatefile("${path.module}/../../monitoring/dashboards/online-shop-dev/queries/${name}.promql.tftpl", {
        project_id = var.project_id
        cluster    = var.gke_cluster_name
        location   = var.gke_location
      })), "deployment_environment_name=\"dev\"", "deployment_environment_name=\"${each.key}\""), "namespace=\"dev\"", "namespace=\"${each.key}\"")
    }
  }), "Online Shop dev", "Online Shop ${each.key}")
}
