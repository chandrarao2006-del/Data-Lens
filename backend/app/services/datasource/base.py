from abc import ABC, abstractmethod
from typing import Any


class DataSource(ABC):
    """Abstract data source interface enabling Level 1 file uploads and Level 2 live connectors."""

    @abstractmethod
    def list_tables(self, session_id: str) -> list[dict[str, Any]]:
        """List available tables in the current session or connection."""

    @abstractmethod
    def get_schema(self, session_id: str, table_id: str) -> list[dict[str, Any]]:
        """Return column metadata for a given table."""

    @abstractmethod
    def query(self, session_id: str, table_id: str, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        """Execute a validated, parameterized read-only query."""
