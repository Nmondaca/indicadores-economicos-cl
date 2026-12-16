"""Notificaciones de fallos y de plazos vencidos (Deadline Alerts).

Si SLACK_WEBHOOK_URL está definido se envían a Slack; si no, solo quedan en el log.
"""

import logging
import os

import httpx

log = logging.getLogger(__name__)


def _webhook() -> str | None:
    return os.environ.get("SLACK_WEBHOOK_URL") or None


def notificar_fallo(context: dict) -> None:
    """`on_failure_callback` de las tareas."""
    ti = context["ti"]
    texto = (
        f":red_circle: Falló `{ti.dag_id}.{ti.task_id}` "
        f"(intento {ti.try_number}, corrida {context['run_id']})"
    )
    log.error(texto)
    if url := _webhook():
        httpx.post(url, json={"text": texto}, timeout=10)


async def alerta_deadline(context: dict | None = None, **kwargs) -> None:
    """Callback de DeadlineAlert; Airflow lo ejecuta en el triggerer."""
    dag_id = kwargs.get("dag_id") or (context or {}).get("dag_id", "?")
    texto = f":hourglass: `{dag_id}` superó su plazo de {kwargs.get('plazo', '?')} sin terminar"
    log.warning(texto)
    if url := _webhook():
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(url, json={"text": texto})
