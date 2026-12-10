# Cloud Deploy orchestrates progression; Binary Authorization remains admission.
# Namespace selection is in the matching Skaffold profile's rendered manifests:
# Cloud Deploy GKE targets have no namespace field.
# Only dev is shared with Online Shop. Stage/prod were sample-only.
# Retain the legacy dev description to avoid an unrelated target update.
locals {
  promotion_environments = var.complete_promotion_enabled ? ["dev", "stage", "prod"] : ["dev"]
}

resource "google_project_service" "clouddeploy" {
  project            = var.project_id
  service            = "clouddeploy.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_iam_member" "deploy_clouddeploy_job_runner" {
  project = var.project_id
  role    = "roles/clouddeploy.jobRunner"
  member  = "serviceAccount:${google_service_account.deploy.email}"
}

# Short retention protects source and outputs during the initial execution window.
# Seven-day cleanup is an MVP storage lifetime, not a promotion deadline.
resource "google_storage_bucket" "clouddeploy_artifacts" {
  project                     = var.project_id
  name                        = "${var.project_id}-clouddeploy"
  location                    = var.region
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false

  retention_policy {
    retention_period = 86400
    is_locked        = false
  }

  versioning {
    enabled = false
  }

  soft_delete_policy {
    retention_duration_seconds = 604800
  }

  lifecycle_rule {
    condition {
      age = 7
    }
    action {
      type = "Delete"
    }
  }
}

resource "google_clouddeploy_target" "environment" {
  for_each         = toset(local.promotion_environments)
  project          = var.project_id
  location         = var.region
  name             = each.value
  description      = each.value == "dev" ? "Sample service in the dev namespace; selected by the matching Skaffold profile." : "Internal complete application demonstration in the ${each.value} namespace."
  require_approval = each.value != "dev"

  gke {
    # Preserve target identity/history while the same named cluster is absent.
    cluster = "projects/${var.project_id}/locations/${var.gke_location}/clusters/${var.gke_cluster_name}"
  }

  execution_configs {
    usages           = ["RENDER", "DEPLOY"]
    service_account  = google_service_account.deploy.email
    artifact_storage = "gs://${google_storage_bucket.clouddeploy_artifacts.name}/rendered/${each.value}"
  }

  depends_on = [
    google_container_cluster.platform,
    google_project_service.clouddeploy,
    google_project_iam_member.deploy_clouddeploy_job_runner,
    google_project_iam_member.deploy_gke_developer,
  ]
}
