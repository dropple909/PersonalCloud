"""Routes du panneau d'administration, protégées sur chaque requête."""

from typing import Annotated, NoReturn
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.admin.service import AdminInputError, AdminService, PERMISSION_CATALOG
from app.api.dependencies import get_current_admin, get_database, get_settings
from app.core.config import Settings
from app.storage.service import LocalStorage
from app.users.service import UserAlreadyExistsError, UserInputError, UserPermissionError


router = APIRouter(prefix="/admin", tags=["administration"])
Database = Annotated[sqlite3.Connection, Depends(get_database)]
CurrentAdmin = Annotated[sqlite3.Row, Depends(get_current_admin)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]


class AdminCreateUserRequest(BaseModel):
    """Champs que l'admin peut définir lors de la création d'un compte."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=32)
    display_name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=12, max_length=128)
    is_admin: bool = False


class AdminUpdateUserRequest(BaseModel):
    """Champs modifiables d'un compte; les valeurs absentes restent inchangées."""

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    is_admin: bool | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=12, max_length=128)


class UserStatusRequest(BaseModel):
    """État actif explicite pour suspendre ou réactiver un compte."""

    model_config = ConfigDict(extra="forbid")

    active: bool


class ApprovalRequest(BaseModel):
    """Décision d'un admin sur une demande d'inscription en attente."""

    model_config = ConfigDict(extra="forbid")

    approved: bool


class PermissionsRequest(BaseModel):
    """Liste complète des permissions standards à attribuer au compte."""

    model_config = ConfigDict(extra="forbid")

    permissions: list[str] = Field(max_length=len(PERMISSION_CATALOG))


class ServerSettingsRequest(BaseModel):
    """Réglages applicatifs modifiables depuis l'administration."""

    model_config = ConfigDict(extra="forbid")

    signup_mode: str = Field(min_length=1, max_length=32)
    max_upload_size_bytes: int = Field(ge=1024, le=2 * 1024 * 1024 * 1024)


def get_admin_service(settings: Settings = Depends(get_settings)) -> AdminService:
    """Construit un service avec la racine utilisateur configurée."""
    return AdminService(settings.users_path)


AdminServiceDependency = Annotated[AdminService, Depends(get_admin_service)]


def _translate_admin_error(error: Exception) -> NoReturn:
    """Convertit les erreurs du service en réponses HTTP contrôlées."""
    if isinstance(error, UserAlreadyExistsError):
        raise HTTPException(status_code=409, detail=str(error)) from error
    if isinstance(error, (AdminInputError, UserInputError)):
        raise HTTPException(status_code=400, detail=str(error)) from error
    if isinstance(error, UserPermissionError):
        raise HTTPException(status_code=409, detail=str(error)) from error
    if isinstance(error, LookupError):
        raise HTTPException(status_code=404, detail=str(error)) from error
    raise HTTPException(status_code=400, detail="Opération d'administration refusée.") from error


@router.get("/dashboard")
def get_dashboard(
    connection: Database,
    admin: CurrentAdmin,
    service: AdminServiceDependency,
) -> dict[str, object]:
    """Retourne les compteurs d'utilisateurs, stockage et inscription."""
    try:
        return service.get_dashboard(connection, admin["id"])
    except (AdminInputError, UserPermissionError, LookupError) as error:
        _translate_admin_error(error)


@router.get("/users")
def list_users(
    connection: Database,
    admin: CurrentAdmin,
    service: AdminServiceDependency,
) -> list[dict[str, object]]:
    """Liste tous les comptes avec dates, approbation et usage physique du disque."""
    try:
        return service.list_users(connection, admin["id"])
    except (AdminInputError, UserPermissionError, LookupError) as error:
        _translate_admin_error(error)


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: AdminCreateUserRequest,
    connection: Database,
    admin: CurrentAdmin,
    settings: SettingsDependency,
) -> dict[str, object]:
    """Crée un compte; seul l'admin authentifié peut accorder le rôle admin."""
    try:
        user = AdminService(settings.users_path).users.create_user(
            connection,
            payload.username,
            payload.display_name,
            payload.password,
            is_admin=payload.is_admin,
            actor_user_id=admin["id"],
        )
        return dict(user)
    except (UserAlreadyExistsError, UserInputError, UserPermissionError, LookupError) as error:
        _translate_admin_error(error)


@router.patch("/users/{user_id}")
def update_user(
    user_id: int,
    payload: AdminUpdateUserRequest,
    connection: Database,
    admin: CurrentAdmin,
    settings: SettingsDependency,
) -> dict[str, object]:
    """Met à jour profil, mot de passe, statut et rôle avec garde dernier admin."""
    try:
        return AdminService(settings.users_path).update_user(
            connection,
            admin["id"],
            user_id,
            display_name=payload.display_name,
            is_admin=payload.is_admin,
            is_active=payload.is_active,
            password=payload.password,
        )
    except (UserAlreadyExistsError, UserInputError, UserPermissionError, LookupError) as error:
        _translate_admin_error(error)


@router.post("/users/{user_id}/status")
def set_user_status(
    user_id: int,
    payload: UserStatusRequest,
    connection: Database,
    admin: CurrentAdmin,
    settings: SettingsDependency,
) -> dict[str, object]:
    """Suspend ou réactive un utilisateur; les sessions sont révoquées à la suspension."""
    try:
        return AdminService(settings.users_path).set_user_active(
            connection,
            admin["id"],
            user_id,
            payload.active,
        )
    except (UserAlreadyExistsError, UserInputError, UserPermissionError, LookupError) as error:
        _translate_admin_error(error)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_user(
    user_id: int,
    connection: Database,
    admin: CurrentAdmin,
    settings: SettingsDependency,
):
    """Archive un compte et révoque ses sessions sans effacer ses fichiers."""
    try:
        AdminService(settings.users_path).users.delete_user(
            connection,
            user_id,
            actor_user_id=admin["id"],
        )
    except (UserAlreadyExistsError, UserInputError, UserPermissionError, LookupError) as error:
        _translate_admin_error(error)
    return None


@router.post("/users/{user_id}/approval")
def decide_registration(
    user_id: int,
    payload: ApprovalRequest,
    connection: Database,
    admin: CurrentAdmin,
    settings: SettingsDependency,
) -> dict[str, object]:
    """Approuve ou rejette un compte créé en mode validation admin."""
    try:
        return AdminService(settings.users_path).approve_registration(
            connection,
            admin["id"],
            user_id,
            payload.approved,
        )
    except (AdminInputError, UserPermissionError, LookupError) as error:
        _translate_admin_error(error)


@router.get("/permissions/catalog")
def get_permission_catalog(_admin: CurrentAdmin) -> dict[str, str]:
    """Expose les permissions connues uniquement à l'interface d'administration."""
    return dict(PERMISSION_CATALOG)


@router.get("/users/{user_id}/permissions")
def get_user_permissions(
    user_id: int,
    connection: Database,
    admin: CurrentAdmin,
    settings: SettingsDependency,
) -> dict[str, object]:
    """Retourne la liste des permissions attribuées à un compte."""
    try:
        return {
            "user_id": user_id,
            "permissions": AdminService(settings.users_path).get_user_permissions(
                connection,
                admin["id"],
                user_id,
            ),
        }
    except (AdminInputError, UserPermissionError, LookupError) as error:
        _translate_admin_error(error)


@router.put("/users/{user_id}/permissions")
def update_user_permissions(
    user_id: int,
    payload: PermissionsRequest,
    connection: Database,
    admin: CurrentAdmin,
    settings: SettingsDependency,
) -> dict[str, object]:
    """Remplace les permissions d'un compte standard et journalise l'action."""
    try:
        permissions = AdminService(settings.users_path).set_user_permissions(
            connection,
            admin["id"],
            user_id,
            payload.permissions,
        )
        return {"user_id": user_id, "permissions": permissions}
    except (AdminInputError, UserPermissionError, LookupError) as error:
        _translate_admin_error(error)


@router.get("/settings")
def get_server_settings(
    connection: Database,
    admin: CurrentAdmin,
    settings: SettingsDependency,
) -> dict[str, object]:
    """Retourne les réglages non secrets et l'état d'exécution courant."""
    return AdminService(settings.users_path).get_server_settings(
        connection,
        admin["id"],
        default_upload_limit=settings.max_upload_size_bytes,
        session_ttl_seconds=settings.session_ttl_seconds,
        cookie_secure=settings.session_cookie_secure,
        bind_address=settings.bind_address,
        server_port=settings.server_port,
    )


@router.put("/settings")
def update_server_settings(
    payload: ServerSettingsRequest,
    request: Request,
    connection: Database,
    admin: CurrentAdmin,
    settings: SettingsDependency,
) -> dict[str, object]:
    """Persiste les réglages et met immédiatement à jour le quota mémoire."""
    try:
        values = AdminService(settings.users_path).set_server_settings(
            connection,
            admin["id"],
            signup_mode=payload.signup_mode,
            max_upload_size_bytes=payload.max_upload_size_bytes,
        )
    except (AdminInputError, UserPermissionError) as error:
        _translate_admin_error(error)
    upload_limit = values["max_upload_size_bytes"]
    if not isinstance(upload_limit, int):
        raise RuntimeError("La limite d'upload persistée n'est pas un entier.")
    storage: LocalStorage = request.app.state.storage
    storage.max_upload_size_bytes = upload_limit
    # Le middleware de limite du corps lit désormais cette même valeur dynamique.
    return values


@router.get("/audit")
def list_audit_events(
    connection: Database,
    admin: CurrentAdmin,
    settings: SettingsDependency,
    limit: int = Query(default=100, ge=1, le=200),
) -> list[dict[str, object]]:
    """Retourne les événements d'audit récents sans données de secret."""
    return AdminService(settings.users_path).list_audit_events(connection, admin["id"], limit)


@router.get("/status")
def get_server_status(_admin: CurrentAdmin, settings: SettingsDependency) -> dict[str, object]:
    """Expose uniquement état, version et adresse de bind non sensible."""
    return {
        "status": "running",
        "version": "0.1.0-alpha.1",
        "bind_address": settings.bind_address,
        "port": settings.server_port,
        "max_upload_size_bytes": settings.max_upload_size_bytes,
    }
