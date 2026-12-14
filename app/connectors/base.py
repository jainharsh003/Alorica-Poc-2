"""The interface every document source implements.

Ingestion only talks to this interface, so adding a source (another SharePoint
site, OneDrive, a file share) never touches parsing, embedding or search code.
"""
from abc import ABC, abstractmethod
from collections.abc import Iterator

from app.models import SourceFile

SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".xlsx", ".xlsm", ".xls",
    ".txt", ".md", ".csv",
    ".vtt", ".srt",
}


class Connector(ABC):
    name: str

    @abstractmethod
    def list_files(self) -> Iterator[SourceFile]:
        """Yield every supported file currently in the source (metadata only, no download)."""

    @abstractmethod
    def read_bytes(self, f: SourceFile) -> bytes:
        """Download one file's content."""


def get_connector(name: str, **kwargs) -> Connector:
    if name == "local":
        from app.connectors.local_folder import LocalFolderConnector
        return LocalFolderConnector(**kwargs)
    if name == "sharepoint":
        from app.connectors.sharepoint import SharePointConnector
        return SharePointConnector(**kwargs)
    raise ValueError(f"Unknown source '{name}'. Use 'local' or 'sharepoint'.")
