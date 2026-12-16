FROM apache/airflow:3.3.2-python3.12

# dbt va en su propio entorno virtual para que sus dependencias no choquen con las de Airflow
USER root
RUN mkdir -p /opt/dbt-venv && chown airflow: /opt/dbt-venv
USER airflow
RUN python -m venv /opt/dbt-venv \
    && /opt/dbt-venv/bin/pip install --no-cache-dir dbt-core==1.12.6 dbt-bigquery==1.12.1

# Dependencias de los extractores; se fija la versión de Airflow para que pip no la cambie
COPY requirements-airflow.txt /tmp/requirements-airflow.txt
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" -r /tmp/requirements-airflow.txt
