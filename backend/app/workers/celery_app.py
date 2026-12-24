"""Celery application, queues, beat schedule, and worker lifecycle hooks."""

from __future__ import annotations

import logging

from celery import Celery
from kombu import Queue

from app.config import assert_secure_secret_key, settings

logger = logging.getLogger(__name__)

PIPELINE_QUEUES = ("monitor", "process", "notify", "forge", "outreach")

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
        "app.workers.outreach_tasks",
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
    worker_max_tasks_per_child=25,
    worker_max_memory_per_child=180000,
    worker_proc_alive_timeout=60.0,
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
        "app.workers.outreach_tasks.*": {"queue": "outreach"},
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
            "schedule": 15.0,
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
        "sync-due-email-accounts": {
            "task": "app.workers.outreach_tasks.sync_due_email_accounts",
            "schedule": 600.0,
        },
        "run-due-outreach-campaigns": {
            "task": "app.workers.outreach_tasks.run_due_outreach_campaigns",
            "schedule": 600.0,
        },
        "process-due-outreach-followups": {
            "task": "app.workers.outreach_tasks.process_due_followups_task",
            "schedule": 600.0,
        },
        "sweep-approved-outreach-messages": {
            "task": "app.workers.outreach_tasks.sweep_approved_outreach_messages",
            "schedule": 120.0,
        },
    },
)


_heartbeat_stop_event = None
_heartbeat_thread = None


def _extract_worker_queues(sender) -> set[str]:
    """Return the set of queue names the Celery worker consumer is subscribed to."""
    queues: set[str] = set()
    tc = getattr(sender, "task_consumer", None)
    if tc is not None:
        for q in getattr(tc, "queues", None) or ():
            name = getattr(q, "name", None) or (q if isinstance(q, str) else None)
            if name:
                queues.add(str(name))
    if not queues:
        app_obj = getattr(sender, "app", None)
        amqp_queues = getattr(getattr(app_obj, "amqp", None), "queues", None)
        if isinstance(amqp_queues, dict):
            queues.update(str(k) for k in amqp_queues.keys())
    return queues


def _register_signals() -> None:
    import threading

    from celery.signals import (
        setup_logging,
        task_postrun,
        worker_process_init,
        worker_ready,
        worker_shutdown,
    )

    @setup_logging.connect
    def _configure_worker_logging(loglevel=None, **_kwargs) -> None:
        from app.logging_config import configure_logging

        level = logging.getLevelName(loglevel) if isinstance(loglevel, int) else loglevel
        configure_logging(level or None)

    @worker_process_init.connect
    def _on_worker_init(**_kwargs) -> None:
        assert_secure_secret_key()

    @worker_ready.connect
    def _on_worker_ready(sender=None, **_kwargs) -> None:
        """Keep Redis heartbeats fresh from a background thread so queue backlogs never cause false offline status."""
        global _heartbeat_stop_event, _heartbeat_thread
        from app.workers.scheduler_tasks import touch_worker_heartbeats

        queues = _extract_worker_queues(sender)
        if not queues:
            return
        if _heartbeat_stop_event is not None:
            _heartbeat_stop_event.set()
        stop_ev = threading.Event()
        _heartbeat_stop_event = stop_ev

        def _loop() -> None:
            while not stop_ev.is_set():
                touch_worker_heartbeats(queues)
                stop_ev.wait(30.0)

        t = threading.Thread(target=_loop, name="autojobs-worker-heartbeat", daemon=True)
        _heartbeat_thread = t
        t.start()

    @worker_shutdown.connect
    def _on_worker_shutdown(**_kwargs) -> None:
        global _heartbeat_stop_event
        if _heartbeat_stop_event is not None:
            _heartbeat_stop_event.set()

    @task_postrun.connect
    def _on_task_postrun(sender=None, **_kwargs) -> None:
        from app.workers.scheduler_tasks import touch_worker_heartbeats

        name = getattr(sender, "name", "") or ""
        if name.startswith(("app.workers.monitor_tasks.", "app.workers.scheduler_tasks.")):
            touch_worker_heartbeats({"monitor"})
        elif name.startswith(("app.workers.process_tasks.", "app.workers.notify_tasks.")):
            touch_worker_heartbeats({"process"})
        elif name.startswith("app.workers.outreach_tasks."):
            touch_worker_heartbeats({"outreach"})


_register_signals()
