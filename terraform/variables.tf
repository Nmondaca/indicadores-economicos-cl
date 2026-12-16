variable "project_id" {
  description = "ID del proyecto de GCP"
  type        = string
}

variable "region" {
  description = "Región del bucket y de los datasets (deben coincidir para cargar de GCS a BigQuery)"
  type        = string
  default     = "southamerica-west1"
}

variable "desarrollador" {
  description = "Correo de tu cuenta de Google; podrá impersonar la cuenta de servicio del pipeline"
  type        = string
}

variable "github_repo" {
  description = "Repositorio usuario/repositorio autorizado desde GitHub Actions. Vacío = no crea los recursos de CI"
  type        = string
  default     = ""
}

variable "dias_retencion_raw" {
  description = "Días que se guardan los archivos crudos en GCS antes de borrarse"
  type        = number
  default     = 365
}
