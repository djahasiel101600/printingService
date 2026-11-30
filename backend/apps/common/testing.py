"""Reusable factories and scripted gateway fakes for backend tests."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any

from apps.accounts.models import User
from apps.orders.models import Order
from apps.payments.models import Payment
from apps.printing.models import PrintJob


def create_user(**overrides) -> User:
    index = User.objects.count() + 1
    values = {
        "username": f"user{index}@print.local",
        "email": f"user{index}@print.local",
        "role": User.Role.CLIENT,
    }
    values.update(overrides)
    return User.objects.create(**values)


def create_order(**overrides) -> Order:
    values = {"subtotal": 1800}
    values.update(overrides)
    return Order.objects.create(**values)


def create_payment(order: Order, **overrides) -> Payment:
    index = Payment.objects.count() + 1
    values = {
        "order": order,
        "payment_intent_id": f"pi_test_{index}",
        "amount": order.balance_due or order.subtotal,
        "method": "qrph",
        "status": Payment.Status.PENDING,
    }
    values.update(overrides)
    return Payment.objects.create(**values)


def create_print_job(order: Order, **overrides) -> PrintJob:
    values = {"order": order, "status": PrintJob.JobStatus.CREATED}
    values.update(overrides)
    return PrintJob.objects.create(**values)


@dataclass
class ScriptedPayMongoClient:
    """Small fake with queued results/exceptions and a call log."""

    script: deque[Any] = field(default_factory=deque)
    calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = field(default_factory=list)

    def _next(self, operation: str, *args, **kwargs):
        self.calls.append((operation, args, kwargs))
        if not self.script:
            raise AssertionError(f"No scripted response for {operation}")
        result = self.script.popleft()
        if isinstance(result, BaseException):
            raise result
        return result

    def create_payment_intent(self, *args, **kwargs):
        return self._next("create_payment_intent", *args, **kwargs)

    def create_payment_method(self, *args, **kwargs):
        return self._next("create_payment_method", *args, **kwargs)

    def attach_payment_method(self, *args, **kwargs):
        return self._next("attach_payment_method", *args, **kwargs)

    def create_refund(self, *args, **kwargs):
        return self._next("create_refund", *args, **kwargs)


@dataclass
class ScriptedEpsonClient:
    """Small fake for printer timeout/rejection/recovery tests."""

    script: deque[Any] = field(default_factory=deque)
    calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = field(default_factory=list)

    def _next(self, operation: str, *args, **kwargs):
        self.calls.append((operation, args, kwargs))
        if not self.script:
            raise AssertionError(f"No scripted response for {operation}")
        result = self.script.popleft()
        if isinstance(result, BaseException):
            raise result
        return result

    def create_job(self, *args, **kwargs):
        return self._next("create_job", *args, **kwargs)

    def upload_file(self, *args, **kwargs):
        return self._next("upload_file", *args, **kwargs)

    def execute_job(self, *args, **kwargs):
        return self._next("execute_job", *args, **kwargs)

    def cancel_job(self, *args, **kwargs):
        return self._next("cancel_job", *args, **kwargs)

    def get_job_status(self, *args, **kwargs):
        return self._next("get_job_status", *args, **kwargs)

    def job_status(self, *args, **kwargs):
        return self.get_job_status(*args, **kwargs)
