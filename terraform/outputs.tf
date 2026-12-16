output "bucket_raw" {
  description = "Valor para GCS_BUCKET en .env"
  value       = google_storage_bucket.raw.name
}

output "sa_pipeline" {
  description = "Cuenta de servicio a impersonar en local y en Airflow"
  value       = google_service_account.pipeline.email
}

output "sa_ci" {
  description = "Valor para el secreto GCP_SA_CI de GitHub"
  value       = one(google_service_account.ci[*].email)
}

output "wif_provider" {
  description = "Valor para el secreto GCP_WIF_PROVIDER de GitHub"
  value       = one(google_iam_workload_identity_pool_provider.github[*].name)
}
