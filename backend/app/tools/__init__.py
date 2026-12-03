"""Tool catalogue. One module per tool; each tool declares one scope, its audience and its argument model."""

from .base import Tool
from .issue_refund import IssueRefund
from .read_customer_record import ReadCustomerRecord
from .read_ticket import ReadTicket

TOOLS: dict[str, Tool] = {tool.spec.name: tool for tool in (ReadTicket(), ReadCustomerRecord(), IssueRefund())}
