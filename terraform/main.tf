locals {
  con_ci = var.github_repo != ""

  apis = [
    "bigquery.googleapis.com",
    "storage.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com",
    "sts.googleapis.com",
  ]

  # Datasets de producción (uno por capa) y los de desarrollo y CI, donde dbt deja todo junto
  datasets = {
    raw          = "Observaciones crudas que carga Airflow"
    staging      = "dbt: modelos de staging y seeds"
    intermediate = "dbt: modelos intermedios"
    marts        = "dbt: tablas finales para análisis y dashboards"
    dbt_dev      = "dbt: desarrollo local"
    dbt_ci       = "dbt: ejecuciones de GitHub Actions"
  }
}

resource "google_project_service" "apis" {
  for_each           = toset(local.apis)
  service            = each.value
  disable_on_destroy = false
}

# --- Almacenamiento ---------------------------------------------------------

resource "google_storage_bucket" "raw" {
  name                        = "${var.project_id}-indicadores-raw"
  location                    = var.region
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = true

  lifecycle_rule {
    condition { age = var.dias_retencion_raw }
    action { type = "Delete" }
  }

  depends_on = [google_project_service.apis]
}

resource "google_bigquery_dataset" "datasets" {
  for_each                   = local.datasets
  dataset_id                 = each.key
  description                = each.value
  location                   = var.region
  delete_contents_on_destroy = true

  depends_on = [google_project_service.apis]
}

resource "google_bigquery_table" "observaciones" {
  dataset_id          = google_bigquery_dataset.datasets["raw"].dataset_id
  table_id            = "observaciones"
  description         = "Una fila por fuente, código de serie y fecha. Se carga con MERGE desde Airflow."
  deletion_protection = false

  time_partitioning {
    type  = "MONTH"
    field = "fecha"
  }
  clustering = ["fuente", "codigo"]

  schema = jsonencode([
    { name = "fuente", type = "STRING", mode = "REQUIRED", description = "bde, cmf o mindicador" },
    { name = "codigo", type = "STRING", mode = "REQUIRED", description = "Código de la serie en la fuente" },
    { name = "fecha", type = "DATE", mode = "REQUIRED" },
    { name = "valor", type = "FLOAT64", mode = "REQUIRED" },
    { name = "ingestado_en", type = "TIMESTAMP", mode = "REQUIRED", description = "Última inserción o cambio" },
  ])
}

# --- Cuenta de servicio del pipeline (Airflow + dbt) ---------------------------

resource "google_service_account" "pipeline" {
  account_id   = "sa-indicadores-pipeline"
  display_name = "Pipeline de indicadores (Airflow y dbt)"
}

resource "google_project_iam_member" "pipeline_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = google_service_account.pipeline.member
}

resource "google_bigquery_dataset_iam_member" "pipeline_editor" {
  for_each   = toset(["raw", "staging", "intermediate", "marts", "dbt_dev"])
  dataset_id = google_bigquery_dataset.datasets[each.key].dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = google_service_account.pipeline.member
}

resource "google_storage_bucket_iam_member" "pipeline_objetos" {
  bucket = google_storage_bucket.raw.name
  role   = "roles/storage.objectUser"
  member = google_service_account.pipeline.member
}

# Sin llaves JSON: tu usuario impersona la cuenta de servicio
# (gcloud auth application-default login --impersonate-service-account=...)
resource "google_service_account_iam_member" "desarrollador_impersona" {
  service_account_id = google_service_account.pipeline.name
  role               = "roles/iam.serviceAccountTokenCreator"
  member             = "user:${var.desarrollador}"
}

# --- CI: GitHub Actions con Workload Identity Federation (sin llaves) ---------
# Solo se crea si var.github_repo tiene valor.

resource "google_service_account" "ci" {
  count        = local.con_ci ? 1 : 0
  account_id   = "sa-indicadores-ci"
  display_name = "GitHub Actions (dbt build contra dbt_ci)"
}

resource "google_project_iam_member" "ci_job_user" {
  count   = local.con_ci ? 1 : 0
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = google_service_account.ci[0].member
}

resource "google_bigquery_dataset_iam_member" "ci_editor" {
  count      = local.con_ci ? 1 : 0
  dataset_id = google_bigquery_dataset.datasets["dbt_ci"].dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = google_service_account.ci[0].member
}

# El CI lee la fuente real (raw) pero solo escribe en dbt_ci
resource "google_bigquery_dataset_iam_member" "ci_lee_raw" {
  count      = local.con_ci ? 1 : 0
  dataset_id = google_bigquery_dataset.datasets["raw"].dataset_id
  role       = "roles/bigquery.dataViewer"
  member     = google_service_account.ci[0].member
}

resource "google_iam_workload_identity_pool" "github" {
  count                     = local.con_ci ? 1 : 0
  workload_identity_pool_id = "github"
  display_name              = "GitHub Actions"
  depends_on                = [google_project_service.apis]
}

resource "google_iam_workload_identity_pool_provider" "github" {
  count                              = local.con_ci ? 1 : 0
  workload_identity_pool_id          = google_iam_workload_identity_pool.github[0].workload_identity_pool_id
  workload_identity_pool_provider_id = "github-oidc"
  display_name                       = "GitHub OIDC"

  attribute_mapping = {
    "google.subject"       = "assertion.sub"
    "attribute.repository" = "assertion.repository"
  }
  # Solo este repositorio puede obtener credenciales
  attribute_condition = "assertion.repository == \"${var.github_repo}\""

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

resource "google_service_account_iam_member" "ci_wif" {
  count              = local.con_ci ? 1 : 0
  service_account_id = google_service_account.ci[0].name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github[0].name}/attribute.repository/${var.github_repo}"
}
