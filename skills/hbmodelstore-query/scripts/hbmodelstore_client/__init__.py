"""Copy this directory into a project to reuse the Skill's HTTP/Excel client."""

from .query import query_data
from .wind_excel import WindExcel

__all__ = ["WindExcel", "query_data"]
