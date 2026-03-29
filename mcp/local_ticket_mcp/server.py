# Placeholder MCP server entrypoint. A full MCP server would implement stdio/websocket
# per the MCP spec and expose tools: list_issues, search_issues, get_issue, create_issue.
# For this assignment scaffold, we document the intended tool signatures and leave
# implementation to a follow-up commit.

from typing import Any, Dict, List
import os
import httpx

BASE_URL = os.getenv("LOCAL_TICKET_BASE_URL", "https://klaire-ticket-service.web.app").rstrip("/")


async def list_issues(page: int = 1, limit: int = 20) -> List[Dict[str, Any]]:
    url = f"{BASE_URL}/api/issues?page={page}&limit={limit}"
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.get(url)
        r.raise_for_status()
        data = r.json()
        return data.get('issues', data if isinstance(data, list) else [])


async def search_issues(query: str) -> List[Dict[str, Any]]:
    url = f"{BASE_URL}/api/issues?search={query}"
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.get(url)
        r.raise_for_status()
        data = r.json()
        return data.get('issues', data if isinstance(data, list) else [])


async def get_issue(issue_id: str) -> Dict[str, Any]:
    url = f"{BASE_URL}/api/issues/{issue_id}"
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.get(url)
        r.raise_for_status()
        return r.json()


async def create_issue(payload: Dict[str, Any]) -> Dict[str, Any]:
    url = f"{BASE_URL}/api/issues"
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(url, json=payload)
        r.raise_for_status()
        return r.json()
