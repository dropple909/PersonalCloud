"""Endpoints de connexion, déconnexion et identité de session."""

from typing import Annotated
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.dependencies import get_current_session, get_database, get_optional_session
from app.auth.passwords import DUMMY_PASSWORD_HASH, verify_password
from app.auth.rate_limit import (
    RateLimitExceeded,
    clear_login_failures,
    ensure_login_allowed,
    record_login_failure,
)
from app.auth.sessions import create_session, revoke_session
from app.core.config import Settings
from app.users import repository
from app.users.service import (
    UserAlreadyExistsError,
    UserInputError,
    UserPermissionError,
    UserService,
    write_audit,
)


router = APIRouter(prefix="/auth", tags=["authentication"])
Database = Annotated[sqlite3.Connection, Depends(get_database)]
CurrentSession = Annotated[sqlite3.Row, Depends(get_current_session)]


class LoginRequest(BaseModel):
    """Champs nécessaires à une demande de connexion."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class RegistrationRequest(BaseModel):
    """Données de l'inscription publique; aucun rôle ne peut être demandé."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=32)
    display_name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=12, max_length=128)


class UserResponse(BaseModel):
    """Informations publiques d'un compte, sans hash ou jeton."""

    id: int
    username: str
    display_name: str
    is_admin: bool
    is_active: bool
    created_at: str
    last_login_at: str | None = None


@router.post("/login", response_model=UserResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    connection: Database,
) -> UserResponse:
    """Vérifie les identifiants, crée une session et la place en cookie HttpOnly."""
    username = payload.username.strip().casefold()
    remote_host = request.client.host if request.client is not None else None
    try:
        ensure_login_allowed(connection, remote_host, username)
    except RateLimitExceeded as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": str(error.retry_after_seconds)},
        ) from error

    user = repository.find_by_username(connection, username)
    # Même sans compte, Argon2 effectue un hash coûteux pour limiter les fuites temporelles.
    candidate_hash = user["password_hash"] if user is not None else DUMMY_PASSWORD_HASH
    password_matches = verify_password(payload.password, candidate_hash)
    if user is None or not user["is_active"] or not password_matches:
        with connection:
            record_login_failure(connection, remote_host, username)
            write_audit(connection, "auth.login_failed")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiant ou mot de passe invalide.",
        )

    settings: Settings = request.app.state.settings
    clear_login_failures(connection, remote_host, username)
    token, _ = create_session(
        connection,
        user["id"],
        settings.session_ttl_seconds,
    )
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="strict",
        path="/api/v1",
    )
    return UserResponse.model_validate(dict(user))


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    payload: RegistrationRequest,
    request: Request,
    connection: Database,
) -> dict[str, str]:
    """Crée un compte non-admin selon le mode d'inscription défini par un admin."""
    settings: Settings = request.app.state.settings
    try:
        created = UserService(settings.users_path).register_user(
            connection,
            username=payload.username,
            display_name=payload.display_name,
            password=payload.password,
        )
    except UserAlreadyExistsError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except UserInputError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except UserPermissionError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error

    if created["approval_status"] == "pending":
        return {"status": "pending", "message": "Votre demande sera examinée par un administrateur."}
    return {"status": "approved", "message": "Compte créé. Vous pouvez vous connecter."}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    connection: Database,
    _session: sqlite3.Row | None = Depends(get_optional_session),
) -> Response:
    """Révoque la session courante, puis supprime le cookie du navigateur."""
    settings: Settings = request.app.state.settings
    revoke_session(connection, request.cookies.get(settings.session_cookie_name))
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/api/v1",
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="strict",
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserResponse)
def get_current_user(session: CurrentSession) -> UserResponse:
    """Retourne l'utilisateur authentifié, sans données d'authentification."""
    return UserResponse.model_validate(dict(session))