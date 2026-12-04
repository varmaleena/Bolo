"""Live Google Workspace (Gmail API & Sheets API) verification helpers (WORKSPACE_MODE=live)."""

from __future__ import annotations

import os
from typing import Any


def _load_oauth_credentials():
    from google.oauth2.credentials import Credentials

    refresh_token = os.getenv("WORKSPACE_REFRESH_TOKEN")
    client_id = os.getenv("WORKSPACE_CLIENT_ID")
    client_secret = os.getenv("WORKSPACE_CLIENT_SECRET")
    if not (refresh_token and client_id and client_secret):
        return None
    return Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=[
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/spreadsheets.readonly",
        ],
    )


def verify_gmail_sent(query: str) -> list[dict[str, Any]]:
    """Query live Gmail Sent folder via Gmail API when OAuth credentials are configured."""
    creds = _load_oauth_credentials()
    if creds is None:
        return []
    from googleapiclient.discovery import build

    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    resp = service.users().messages().list(userId="me", labelIds=["SENT"], q=query, maxResults=5).execute()
    return list(resp.get("messages") or [])


def verify_sheets_row(spreadsheet_id: str, range_name: str = "Shortages & Claims!A:J") -> list[list[Any]]:
    """Read live Google Sheet rows via Sheets API when OAuth credentials are configured."""
    creds = _load_oauth_credentials()
    if creds is None:
        return []
    from googleapiclient.discovery import build

    service = build("sheets", "v4", credentials=creds, cache_discovery=False)
    resp = service.spreadsheets().values().get(spreadsheetId=spreadsheet_id, range=range_name).execute()
    return list(resp.get("values") or [])
