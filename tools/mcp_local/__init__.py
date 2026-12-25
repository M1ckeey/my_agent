"""Expose repository mcp/ under tools.mcp_local without shadowing the external mcp SDK."""
from pathlib import Path

__path__ = [str(Path(__file__).resolve().parents[2] / "mcp")]
