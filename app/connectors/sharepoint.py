"""Reads documents from a SharePoint document library via Microsoft Graph.

Auth: app-only (client credentials) with an Entra ID app registration that has
the `Sites.Selected` application permission, granted on the KB site only.
SharePoint is never modified - this connector only reads.
"""
from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import datetime
from urllib.parse import quote

import httpx
import msal

from app.config import settings
from app.connectors.base import SUPPORTED_EXTENSIONS, Connector
from app.models import SourceFile

GRAPH = "https://graph.microsoft.com/v1.0"


class SharePointConnector(Connector):
    name = "sharepoint"

    def __init__(self, fetch_permissions: bool = True):
        missing = [
            k for k in ("sharepoint_tenant_id", "sharepoint_client_id", "sharepoint_client_secret",
                        "sharepoint_hostname", "sharepoint_site_path")
            if not getattr(settings, k)
        ]
        if missing:
            raise RuntimeError(
                "SharePoint is not configured. Set these in .env: "
                + ", ".join(m.upper() for m in missing)
            )
        self.fetch_permissions = fetch_permissions
        self._app = msal.ConfidentialClientApplication(
            settings.sharepoint_client_id,
            authority=f"https://login.microsoftonline.com/{settings.sharepoint_tenant_id}",
            client_credential=settings.sharepoint_client_secret,
        )
        self._http = httpx.Client(timeout=60, follow_redirects=True)
        self.site_id = self._get(
            f"{GRAPH}/sites/{settings.sharepoint_hostname}:{settings.sharepoint_site_path}"
        )["id"]
        self.drive_id = self._find_drive(settings.sharepoint_library)

    # ---------- HTTP helpers ----------
    def _token(self) -> str:
        # MSAL caches the token and refreshes it when it expires.
        result = self._app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
        if "access_token" not in result:
            raise RuntimeError(f"Could not get a Graph token: {result.get('error_description', result)}")
        return result["access_token"]

    def _request(self, url: str) -> httpx.Response:
        for attempt in range(5):
            r = self._http.get(url, headers={"Authorization": f"Bearer {self._token()}"})
            if r.status_code in (429, 503, 504):  # throttled / busy: honour Retry-After
                time.sleep(int(r.headers.get("Retry-After", 2 ** attempt)))
                continue
            r.raise_for_status()
            return r
        r.raise_for_status()
        return r

    def _get(self, url: str) -> dict:
        return self._request(url).json()

    def _paged(self, url: str) -> Iterator[dict]:
        while url:
            page = self._get(url)
            yield from page.get("value", [])
            url = page.get("@odata.nextLink")

    def _find_drive(self, library: str) -> str:
        drives = list(self._paged(f"{GRAPH}/sites/{self.site_id}/drives"))
        for d in drives:
            if d.get("name", "").lower() == library.lower():
                return d["id"]
        names = ", ".join(d.get("name", "?") for d in drives)
        raise RuntimeError(f"Library '{library}' not found on the site. Available: {names}")

    # ---------- Connector interface ----------
    def list_files(self) -> Iterator[SourceFile]:
        folder = settings.sharepoint_folder.strip("/")
        start = (
            f"{GRAPH}/drives/{self.drive_id}/root:/{quote(folder)}:/children"
            if folder else f"{GRAPH}/drives/{self.drive_id}/root/children"
        )
        yield from self._walk(start)

    def _walk(self, url: str) -> Iterator[SourceFile]:
        for item in self._paged(url):
            if "folder" in item:
                yield from self._walk(f"{GRAPH}/drives/{self.drive_id}/items/{item['id']}/children")
                continue
            if "file" not in item:
                continue
            name = item["name"]
            ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
            if ext not in SUPPORTED_EXTENSIONS:
                continue
            parent = item.get("parentReference", {}).get("path", "").split("root:", 1)[-1].strip("/")
            yield SourceFile(
                source=self.name,
                item_id=item["id"],
                name=name,
                path=f"{parent}/{name}" if parent else name,
                url=item.get("webUrl", ""),
                version=item.get("cTag") or item.get("eTag") or item.get("lastModifiedDateTime", ""),
                modified_at=_parse_dt(item.get("lastModifiedDateTime")),
                size=item.get("size", 0),
                acl=self._permissions(item["id"]) if self.fetch_permissions else [],
            )

    def _permissions(self, item_id: str) -> list[dict]:
        """Who can read the file. Stored with every chunk so production can filter results per user."""
        try:
            perms = self._paged(f"{GRAPH}/drives/{self.drive_id}/items/{item_id}/permissions")
        except httpx.HTTPStatusError:
            return []
        out = []
        for p in perms:
            identities = []
            for key in ("grantedToV2", "grantedTo"):
                if p.get(key):
                    identities.append(p[key])
            identities += p.get("grantedToIdentitiesV2") or p.get("grantedToIdentities") or []
            for ident in identities:
                for kind in ("user", "group", "siteGroup", "siteUser"):
                    if ident.get(kind):
                        out.append({
                            "kind": kind,
                            "id": ident[kind].get("id"),
                            "name": ident[kind].get("displayName") or ident[kind].get("email"),
                            "roles": p.get("roles", []),
                        })
            if p.get("link"):
                out.append({"kind": "link", "scope": p["link"].get("scope"), "roles": p.get("roles", [])})
        return out

    def read_bytes(self, f: SourceFile) -> bytes:
        return self._request(f"{GRAPH}/drives/{self.drive_id}/items/{f.item_id}/content").content


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
