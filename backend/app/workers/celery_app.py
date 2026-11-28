"""Celery application, queues, beat schedule, and worker lifecycle hooks."""

from __future__ import annotations

import logging

from celery import Celery
from kombu import Queue

from app.config import assert_secure_secret_key, settings

logger = logging.getLogger(__name__)

PIPELINE_QUEUES = ("monitor", "process", "notify", "forge")

celery_app = Celery(
    "autojobs",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.workers.scheduler_tasks",
        "app.workers.monitor_tasks",
        "app.workers.process_tasks",
        "app.workers.notify_tasks",
        "app.workers.forge_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=120,
    task_time_limit=180,
    task_default_queue="monitor",
    task_queues=tuple(Queue(name) for name in PIPELINE_QUEUES),
    task_routes={
        "app.workers.scheduler_tasks.*": {"queue": "monitor"},
        "app.workers.monitor_tasks.*": {"queue": "monitor"},
        "app.workers.process_tasks.*": {"queue": "process"},
        "app.workers.notify_tasks.*": {"queue": "notify"},
        "app.workers.forge_tasks.*": {"queue": "forge"},
    },
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "dispatch-due-company-checks": {
            "task": "app.workers.scheduler_tasks.dispatch_due_checks",
            "schedule": 60.0,
        },
        "sweep-pending-notifications": {
            "task": "app.workers.notify_tasks.sweep_pending_outbox",
            "schedule": 60.0,
        },
        "poll-telegram-commands": {
            "task": "app.workers.notify_tasks.poll_telegram_commands",
            "schedule": 5.0,
        },
        "record-worker-heartbeat": {
            "task": "app.workers.scheduler_tasks.record_heartbeat",
            "schedule": 30.0,
        },
        "record-process-worker-heartbeat": {
            "task": "app.workers.process_tasks.record_process_heartbeat",
            "schedule": 30.0,
        },
        "reap-stale-monitoring-runs": {
            "task": "app.workers.scheduler_tasks.reap_stale_monitoring_runs",
            "schedule": 120.0,
        },
        "recover-pending-jobs": {
            "task": "app.workers.process_tasks.recover_pending_jobs",
            "schedule": 120.0,
        },
        "purge-expired-jobs": {
            "task": "app.workers.scheduler_tasks.purge_expired_jobs_task",
            "schedule": 86400.0,
        },
    },
)


def _register_signals() -> None:
    from celery.signals import setup_logging, worker_process_init

    @setup_logging.connect
    def _configure_worker_logging(loglevel=None, **_kwargs) -> None:
        from app.logging_config import configure_logging

        level = logging.getLevelName(loglevel) if isinstance(loglevel, int) else loglevel
        configure_logging(level or None)

    @worker_process_init.connect
    def _on_worker_init(**_kwargs) -> None:
        assert_secure_secret_key()


_register_signals()
