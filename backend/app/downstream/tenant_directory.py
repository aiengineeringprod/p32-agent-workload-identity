"""Tenant-scoped reads of customers and tickets. A record from another tenant is reported as not found."""

from ..errors import DomainError
from .resilience import simulate_read_fault

CUSTOMER_FIELDS = ("customer_id", "name", "plan", "status")  # data minimisation: no email, phone or address
TICKET_FIELDS = ("ticket_id", "subject", "status", "priority")  # the ticket body is not returned


class TenantDirectory:
    def __init__(self, data: dict):
        self._data = data

    def _lookup(self, tenant_id: str, collection: str, key: str) -> dict:
        record = self._data.get(tenant_id, {}).get(collection, {}).get(key)
        if record is None:
            raise DomainError("tool_arguments_invalid", "No matching record exists in this tenant.")
        return record

    async def read_customer(self, tenant_id: str, customer_id: str, fault: str, attempt: int) -> dict:
        await simulate_read_fault(fault, attempt)
        record = self._lookup(tenant_id, "customers", customer_id)
        return {field: record[field] for field in CUSTOMER_FIELDS}

    async def read_ticket(self, tenant_id: str, ticket_id: str, fault: str, attempt: int) -> dict:
        await simulate_read_fault(fault, attempt)
        record = self._lookup(tenant_id, "tickets", ticket_id)
        return {field: record[field] for field in TICKET_FIELDS}
