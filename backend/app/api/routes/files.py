"""Routes de fichiers; les chemins physiques ne sont jamais renvoyés au client."""

from typing import Annotated, Literal, NoReturn
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.datastructures import UploadFile

from app.api.dependencies import get_current_session, get_database, get_settings, get_storage
from app.core.config import Settings
from app.permissions.service import has_permission
from app.storage.service import (
    InvalidStoragePath,
    LocalStorage,
    StorageConflict,
    StorageError,
    StorageItemNotFound,
    StorageLocation,
    StorageOperationFailed,
    UploadTooLarge,
)
from app.users import repository
from app.users.service import write_audit


router = APIRouter(prefix="/files", tags=["files"])
Database = Annotated[sqlite3.Connection, Depends(get_database)]
CurrentSession = Annotated[sqlite3.Row, Depends(get_current_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]
StorageDependency = Annotated[LocalStorage, Depends(get_storage)]
Scope = Literal["personal", "shared"]


class StorageItemResponse(BaseModel):
    """Métadonnées publiques d'un élément de stockage, sans chemin disque."""

    name: str
    path: str
    kind: Literal["file", "directory"]
    is_directory: bool
    size_bytes: int
    media_type: str
    modified_at: str
    created_at: str


class DirectoryResponse(BaseModel):
    """Contenu d'un seul dossier virtuel."""

    scope: Scope
    path: str
    items: list[StorageItemResponse]


class CreateFolderRequest(BaseModel):
    """Dossier enfant à créer dans le parent indiqué."""

    model_config = ConfigDict(extra="forbid")

    parent_path: str = Field(default="", max_length=4096)
    name: str = Field(min_length=1, max_length=255)


class MoveItemRequest(BaseModel):
    """Source et destination logique d'une opération de renommage/déplacement."""

    model_config = ConfigDict(extra="forbid")

    source_path: str = Field(min_length=1, max_length=4096)
    destination_directory: str = Field(default="", max_length=4096)
    new_name: str | None = Field(default=None, min_length=1, max_length=255)


class DeleteItemRequest(BaseModel):
    """Élément à supprimer et confirmation explicite pour un dossier non vide."""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=4096)
    recursive: bool = False


def _location(
    connection: sqlite3.Connection,
    settings: Settings,
    session: sqlite3.Row,
    scope: Scope,
    owner: str | None,
) -> StorageLocation:
    """Choisit une racine connue; un nom de propriétaire exige un administrateur."""
    if scope == "shared":
        if owner is not None:
            raise HTTPException(status_code=400, detail="Le partage public n'a pas de propriétaire cible.")
        return StorageLocation(settings.shared_path, "shared:public", None, "shared")

    target_user = session
    if owner is not None and owner.casefold() != session["username"].casefold():
        if not session["is_admin"]:
            raise HTTPException(status_code=403, detail="Accès refusé.")
        target_user = repository.find_by_username(connection, owner.casefold())
        if target_user is None:
            raise HTTPException(status_code=404, detail="Espace utilisateur introuvable.")

    username = target_user["username"]
    return StorageLocation(
        settings.users_path / username,
        f"user:{target_user['id']}",
        target_user["id"],
        "personal",
    )


def _require_storage_permission(
    connection: sqlite3.Connection,
    session: sqlite3.Row,
    scope: Scope,
    action: Literal["list", "read", "create", "update", "delete"],
) -> None:
    """Vérifie chaque action à partir de la base, sans faire confiance à l'interface."""
    suffix = "shared" if scope == "shared" else "own"
    permission = f"files:{action}_{suffix}"
    if not has_permission(connection, session["id"], permission):
        raise HTTPException(status_code=403, detail="Permission insuffisante.")


def _audit_file_operation(
    connection: sqlite3.Connection,
    session: sqlite3.Row,
    event: str,
    *,
    scope: Scope,
    path: str,
) -> None:
    """Journalise une mutation ou lecture sans chemin physique ni contenu."""
    with connection:
        write_audit(
            connection,
            event,
            actor_user_id=session["id"],
            details={"scope": scope, "path": path[:4096]},
        )


def _raise_storage_error(error: StorageError) -> NoReturn:
    """Convertit les erreurs métier en statuts HTTP sans révéler de chemin local."""
    if isinstance(error, InvalidStoragePath):
        raise HTTPException(status_code=400, detail=str(error)) from error
    if isinstance(error, StorageItemNotFound):
        raise HTTPException(status_code=404, detail=str(error)) from error
    if isinstance(error, StorageConflict):
        raise HTTPException(status_code=409, detail=str(error)) from error
    if isinstance(error, UploadTooLarge):
        raise HTTPException(status_code=413, detail=str(error)) from error
    if isinstance(error, StorageOperationFailed):
        raise HTTPException(status_code=500, detail=str(error)) from error
    raise HTTPException(status_code=400, detail="Opération de stockage refusée.") from error


@router.get("", response_model=DirectoryResponse)
def list_files(
    connection: Database,
    settings: SettingsDependency,
    storage: StorageDependency,
    session: CurrentSession,
    path: str = Query(default="", max_length=4096),
    scope: Scope = Query(default="personal"),
    owner: str | None = Query(default=None, min_length=3, max_length=32),
) -> DirectoryResponse:
    """Liste le dossier demandé après autorisation, dans une racine serveur connue."""
    _require_storage_permission(connection, session, scope, "list")
    location = _location(connection, settings, session, scope, owner)
    try:
        normalized_path = storage.normalize_relative_path(path)
        items = storage.list_directory(connection, location, normalized_path)
    except StorageError as error:
        _raise_storage_error(error)
    return DirectoryResponse(
        scope=scope,
        path=normalized_path,
        items=[StorageItemResponse.model_validate(item) for item in items],
    )


@router.get("/info", response_model=StorageItemResponse)
def get_file_info(
    connection: Database,
    settings: SettingsDependency,
    storage: StorageDependency,
    session: CurrentSession,
    path: str = Query(min_length=1, max_length=4096),
    scope: Scope = Query(default="personal"),
    owner: str | None = Query(default=None, min_length=3, max_length=32),
) -> dict[str, object]:
    """Retourne les métadonnées d'un fichier ou d'un dossier."""
    _require_storage_permission(connection, session, scope, "read")
    location = _location(connection, settings, session, scope, owner)
    try:
        return storage.get_info(connection, location, path)
    except StorageError as error:
        _raise_storage_error(error)


@router.post("/upload", response_model=StorageItemResponse, status_code=status.HTTP_201_CREATED)
async def upload_file(
    request: Request,
    connection: Database,
    settings: SettingsDependency,
    storage: StorageDependency,
    session: CurrentSession,
    path: str = Query(default="", max_length=4096),
    scope: Scope = Query(default="personal"),
    owner: str | None = Query(default=None, min_length=3, max_length=32),
) -> dict[str, object]:
    """Téléverse un fichier multipart dans le dossier, avec limite serveur."""
    _require_storage_permission(connection, session, scope, "create")
    location = _location(connection, settings, session, scope, owner)
    try:
        # L'auth et les permissions sont résolues avant de lire le corps multipart.
        async with request.form(max_files=1, max_fields=1, max_part_size=8192) as form:
            file = form.get("file")
            if len(form) != 1 or not isinstance(file, UploadFile):
                raise HTTPException(status_code=400, detail="Un fichier est requis.")
            uploaded = storage.upload_file(connection, location, path, file.filename or "", file.file)
            _audit_file_operation(
                connection, session, "files.uploaded", scope=scope, path=str(uploaded["path"])
            )
            return uploaded
    except StorageError as error:
        _raise_storage_error(error)


@router.get("/download")
def download_file(
    connection: Database,
    settings: SettingsDependency,
    storage: StorageDependency,
    session: CurrentSession,
    path: str = Query(min_length=1, max_length=4096),
    scope: Scope = Query(default="personal"),
    owner: str | None = Query(default=None, min_length=3, max_length=32),
) -> FileResponse:
    """Envoie un seul fichier contrôlé sans inclure son chemin serveur dans l'URL."""
    _require_storage_permission(connection, session, scope, "read")
    location = _location(connection, settings, session, scope, owner)
    try:
        physical_path, item = storage.download_file(connection, location, path)
    except StorageError as error:
        _raise_storage_error(error)
    _audit_file_operation(connection, session, "files.downloaded", scope=scope, path=path)
    return FileResponse(
        path=physical_path,
        media_type=str(item["media_type"]),
        filename=str(item["name"]),
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/folders", response_model=StorageItemResponse, status_code=status.HTTP_201_CREATED)
def create_folder(
    payload: CreateFolderRequest,
    connection: Database,
    settings: SettingsDependency,
    storage: StorageDependency,
    session: CurrentSession,
    scope: Scope = Query(default="personal"),
    owner: str | None = Query(default=None, min_length=3, max_length=32),
) -> dict[str, object]:
    """Crée un dossier sans écraser un fichier ou un autre dossier existant."""
    _require_storage_permission(connection, session, scope, "create")
    location = _location(connection, settings, session, scope, owner)
    try:
        created = storage.create_directory(connection, location, payload.parent_path, payload.name)
        _audit_file_operation(
            connection, session, "files.folder_created", scope=scope, path=str(created["path"])
        )
        return created
    except StorageError as error:
        _raise_storage_error(error)


@router.patch("/items", response_model=StorageItemResponse)
def move_or_rename_item(
    payload: MoveItemRequest,
    connection: Database,
    settings: SettingsDependency,
    storage: StorageDependency,
    session: CurrentSession,
    scope: Scope = Query(default="personal"),
    owner: str | None = Query(default=None, min_length=3, max_length=32),
) -> dict[str, object]:
    """Renomme ou déplace un fichier/dossier au sein de la même racine."""
    _require_storage_permission(connection, session, scope, "update")
    location = _location(connection, settings, session, scope, owner)
    try:
        moved = storage.move_item(
            connection,
            location,
            payload.source_path,
            payload.destination_directory,
            payload.new_name,
        )
        _audit_file_operation(
            connection, session, "files.item_moved", scope=scope, path=str(moved["path"])
        )
        return moved
    except StorageError as error:
        _raise_storage_error(error)


@router.delete("/items", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(
    payload: DeleteItemRequest,
    connection: Database,
    settings: SettingsDependency,
    storage: StorageDependency,
    session: CurrentSession,
    scope: Scope = Query(default="personal"),
    owner: str | None = Query(default=None, min_length=3, max_length=32),
) -> Response:
    """Supprime un élément après permission; la suppression récursive exige confirmation."""
    _require_storage_permission(connection, session, scope, "delete")
    location = _location(connection, settings, session, scope, owner)
    try:
        storage.delete_item(connection, location, payload.path, recursive=payload.recursive)
        _audit_file_operation(
            connection, session, "files.item_deleted", scope=scope, path=payload.path
        )
    except StorageError as error:
        _raise_storage_error(error)
    return Response(status_code=status.HTTP_204_NO_CONTENT)