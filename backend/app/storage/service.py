"""Opérations sûres sur les fichiers locaux et leur index SQLite."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import mimetypes
import os
import stat
from pathlib import Path
import shutil
import sqlite3
import tempfile
import threading
import unicodedata
from typing import BinaryIO


MAX_NAME_LENGTH = 255
CHUNK_SIZE = 64 * 1024
SYSTEM_ACCOUNT_FILENAMES = {"profile.json", "account.json", ".gitkeep"}
HIDDEN_PREFIXES = (".",)


RESERVED_WINDOWS_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{number}" for number in range(1, 10)),
    *(f"LPT{number}" for number in range(1, 10)),
}


class StorageError(Exception):
    """Erreur de base pour une opération de stockage refusée ou impossible."""


class InvalidStoragePath(StorageError):
    """Le nom ou chemin fourni ne respecte pas les règles de stockage."""


class StorageItemNotFound(StorageError):
    """L'élément demandé n'existe pas dans l'espace autorisé."""


class StorageConflict(StorageError):
    """L'opération entrerait en collision avec un élément déjà présent."""


class UploadTooLarge(StorageError):
    """Le flux reçu dépasse la limite de taille configurée."""


class StorageOperationFailed(StorageError):
    """Une opération locale n'a pas pu être terminée."""


@dataclass(frozen=True)
class StorageLocation:
    """Racine logique choisie par le backend, jamais fournie comme chemin client."""

    path: Path
    storage_root: str
    owner_user_id: int | None
    scope: str


class LocalStorage:
    """Gère un espace physique sous une racine prédéfinie et un index SQL."""

    def __init__(self, max_upload_size_bytes: int):
        self.max_upload_size_bytes = max_upload_size_bytes
        # Le verrou empêche deux requêtes du même processus de remplacer le même nom.
        self._operation_lock = threading.RLock()

    @staticmethod
    def validate_name(name: str) -> str:
        """Valide un unique nom portable, sans chemin ni caractère de contrôle."""
        if not isinstance(name, str):
            raise InvalidStoragePath("Le nom doit être du texte.")
        normalized = unicodedata.normalize("NFC", name)
        if (
            not normalized
            or normalized in {".", ".."}
            or "/" in normalized
            or "\\" in normalized
            or ":" in normalized
            or normalized.endswith((".", " "))
            or normalized.startswith(".pc-upload-")
            or any(unicodedata.category(character) == "Cc" for character in normalized)
        ):
            raise InvalidStoragePath("Ce nom de fichier ou de dossier n'est pas autorisé.")
        if (
            normalized.startswith(HIDDEN_PREFIXES)
            or normalized.casefold() in SYSTEM_ACCOUNT_FILENAMES
        ):
            raise InvalidStoragePath("Ce nom est réservé aux fichiers internes du compte.")
        if len(normalized.encode("utf-16-le")) // 2 > MAX_NAME_LENGTH:
            raise InvalidStoragePath("Le nom dépasse la longueur maximale autorisée.")
        device_name = normalized.split(".", 1)[0].upper()
        if device_name in RESERVED_WINDOWS_NAMES:
            raise InvalidStoragePath("Ce nom est réservé par le système de fichiers Windows.")
        return normalized

    @classmethod
    def normalize_relative_path(cls, relative_path: str) -> str:
        """Accepte un chemin relatif en segments `/` et rejette toute traversée."""
        if not isinstance(relative_path, str) or "\x00" in relative_path:
            raise InvalidStoragePath("Le chemin transmis n'est pas valide.")
        if relative_path == "":
            return ""
        if relative_path.startswith("/") or "\\" in relative_path:
            raise InvalidStoragePath("Un chemin absolu ou Windows n'est pas accepté.")

        parts = relative_path.split("/")
        if any(part in {"", ".", ".."} for part in parts):
            raise InvalidStoragePath("Le chemin contient un segment interdit.")
        return "/".join(cls.validate_name(part) for part in parts)

    @staticmethod
    def _is_hidden_physical_entry(path: Path) -> bool:
        """Détecte les noms internes et l'attribut Windows Caché sans suivre de lien."""
        if path.name.startswith(HIDDEN_PREFIXES) or path.name.casefold() in SYSTEM_ACCOUNT_FILENAMES:
            return True
        if os.name != "nt":
            return False
        try:
            attributes = path.stat(follow_symlinks=False).st_file_attributes
            return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 0x2))
        except OSError:
            return False

    @classmethod
    def resolve_path(
        cls,
        root: Path,
        relative_path: str,
        *,
        allow_root: bool = False,
        must_exist: bool = True,
    ) -> Path:
        """Résout un chemin et vérifie chaque segment avant d'accéder au disque."""
        normalized = cls.normalize_relative_path(relative_path)
        if not normalized and not allow_root:
            raise InvalidStoragePath("Cette opération ne peut pas cibler la racine.")

        root_path = root.resolve(strict=True)
        candidate = root_path
        for segment in normalized.split("/") if normalized else ():
            candidate = candidate / segment
            # Ne jamais suivre un lien, même s'il pointe à l'intérieur de la racine.
            if candidate.is_symlink():
                raise InvalidStoragePath("Les liens symboliques ne sont pas accessibles.")
            if cls._is_hidden_physical_entry(candidate):
                raise InvalidStoragePath("Ce fichier ou dossier interne n'est pas accessible.")
            resolved_candidate = candidate.resolve(strict=False)
            if resolved_candidate != root_path and root_path not in resolved_candidate.parents:
                raise InvalidStoragePath("Le chemin sort de l'espace de stockage autorisé.")

        if must_exist and not candidate.exists():
            raise StorageItemNotFound("Élément introuvable.")
        return candidate

    @staticmethod
    def _timestamp(timestamp: float) -> str:
        """Convertit la date du système de fichiers en UTC ISO-8601."""
        return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec="seconds")

    @classmethod
    def _metadata(
        cls,
        connection: sqlite3.Connection,
        location: StorageLocation,
        relative_path: str,
        physical_path: Path,
    ) -> dict[str, object]:
        """Insère ou rafraîchit les métadonnées sans lire le contenu du fichier."""
        if physical_path.is_symlink():
            raise InvalidStoragePath("Les liens symboliques ne sont pas indexés.")
        stat_result = physical_path.stat(follow_symlinks=False)
        is_directory = physical_path.is_dir()
        name = physical_path.name
        media_type = "inode/directory" if is_directory else (
            mimetypes.guess_type(name)[0] or "application/octet-stream"
        )
        modified_at = cls._timestamp(stat_result.st_mtime)
        birth_time = getattr(stat_result, "st_birthtime", stat_result.st_mtime)
        created_at = cls._timestamp(birth_time)
        size_bytes = 0 if is_directory else stat_result.st_size
        connection.execute(
            """
            INSERT INTO storage_entries (
                storage_root, owner_user_id, relative_path, name, kind,
                size_bytes, media_type, modified_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(storage_root, relative_path) DO UPDATE SET
                owner_user_id = excluded.owner_user_id,
                name = excluded.name,
                kind = excluded.kind,
                size_bytes = excluded.size_bytes,
                media_type = excluded.media_type,
                modified_at = excluded.modified_at
            """,
            (
                location.storage_root,
                location.owner_user_id,
                relative_path,
                name,
                "directory" if is_directory else "file",
                size_bytes,
                media_type,
                modified_at,
                created_at,
            ),
        )
        return {
            "name": name,
            "path": relative_path,
            "kind": "directory" if is_directory else "file",
            "is_directory": is_directory,
            "size_bytes": size_bytes,
            "media_type": media_type,
            "modified_at": modified_at,
            "created_at": created_at,
        }

    @staticmethod
    def _parent_path(relative_path: str) -> str:
        """Retourne le dossier parent au format virtuel utilisé par l'API."""
        return relative_path.rpartition("/")[0]

    def list_directory(
        self,
        connection: sqlite3.Connection,
        location: StorageLocation,
        relative_path: str = "",
    ) -> list[dict[str, object]]:
        """Liste un seul dossier, indexe ses enfants et ignore les liens spéciaux."""
        directory = self.resolve_path(location.path, relative_path, allow_root=True)
        if not directory.is_dir():
            raise InvalidStoragePath("Le chemin demandé n'est pas un dossier.")

        items: list[dict[str, object]] = []
        present_paths: set[str] = set()
        with self._operation_lock, connection:
            try:
                with os.scandir(directory) as entries:
                    for entry in entries:
                        if (
                            entry.name.startswith(HIDDEN_PREFIXES)
                            or entry.name.casefold() in SYSTEM_ACCOUNT_FILENAMES
                            or entry.is_symlink()
                            or self._is_hidden_physical_entry(Path(entry.path))
                        ):
                            continue
                        if not (entry.is_dir(follow_symlinks=False) or entry.is_file(follow_symlinks=False)):
                            continue
                        name = self.validate_name(entry.name)
                        child_relative_path = f"{relative_path}/{name}" if relative_path else name
                        item = self._metadata(
                            connection,
                            location,
                            child_relative_path,
                            Path(entry.path),
                        )
                        items.append(item)
                        present_paths.add(child_relative_path)
            except OSError as error:
                raise StorageOperationFailed("Impossible de lire ce dossier.") from error

            # Supprime les lignes d'index devenues obsolètes si un fichier a été retiré localement.
            indexed_paths = connection.execute(
                "SELECT relative_path FROM storage_entries WHERE storage_root = ?",
                (location.storage_root,),
            ).fetchall()
            for row in indexed_paths:
                indexed_path = row["relative_path"]
                if self._parent_path(indexed_path) == relative_path and indexed_path not in present_paths:
                    connection.execute(
                        "DELETE FROM storage_entries WHERE storage_root = ? AND relative_path = ?",
                        (location.storage_root, indexed_path),
                    )

        return sorted(items, key=lambda item: (not item["is_directory"], str(item["name"]).casefold()))

    def get_info(
        self,
        connection: sqlite3.Connection,
        location: StorageLocation,
        relative_path: str,
    ) -> dict[str, object]:
        """Retourne taille, type et date sans révéler le chemin physique."""
        normalized = self.normalize_relative_path(relative_path)
        physical_path = self.resolve_path(location.path, normalized)
        if not (physical_path.is_file() or physical_path.is_dir()):
            raise StorageItemNotFound("Élément introuvable.")
        with self._operation_lock, connection:
            return self._metadata(connection, location, normalized, physical_path)

    def upload_file(
        self,
        connection: sqlite3.Connection,
        location: StorageLocation,
        directory_path: str,
        filename: str,
        source: BinaryIO,
    ) -> dict[str, object]:
        """Écrit un flux par blocs, limite sa taille et refuse tout écrasement."""
        safe_name = self.validate_name(filename)
        normalized_directory = self.normalize_relative_path(directory_path)
        destination_directory = self.resolve_path(
            location.path,
            normalized_directory,
            allow_root=True,
        )
        if not destination_directory.is_dir():
            raise InvalidStoragePath("Le dossier de destination n'existe pas.")

        relative_path = (
            f"{normalized_directory}/{safe_name}" if normalized_directory else safe_name
        )
        destination = self.resolve_path(
            location.path,
            relative_path,
            must_exist=False,
        )
        if destination.exists() or destination.is_symlink():
            raise StorageConflict("Un élément porte déjà ce nom.")

        temporary_path: Path | None = None
        created_destination = False
        try:
            with self._operation_lock:
                descriptor, temporary_name = tempfile.mkstemp(
                    prefix=".pc-upload-",
                    dir=destination_directory,
                )
                temporary_path = Path(temporary_name)
                total_bytes = 0
                with os.fdopen(descriptor, "wb") as output:
                    while True:
                        chunk = source.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        total_bytes += len(chunk)
                        if total_bytes > self.max_upload_size_bytes:
                            raise UploadTooLarge("Le fichier dépasse la limite de téléversement.")
                        output.write(chunk)

                # Le lien dur échoue si la destination a été créée entre-temps.
                os.link(temporary_path, destination)
                created_destination = True
                temporary_path.unlink()
                temporary_path = None
                try:
                    with connection:
                        result = self._metadata(
                            connection,
                            location,
                            relative_path,
                            destination,
                        )
                except Exception:
                    destination.unlink(missing_ok=True)
                    raise
                return result
        except UploadTooLarge:
            raise
        except FileExistsError as error:
            raise StorageConflict("Un élément porte déjà ce nom.") from error
        except (OSError, sqlite3.Error) as error:
            if created_destination:
                destination.unlink(missing_ok=True)
            raise StorageOperationFailed("Le fichier n'a pas pu être enregistré.") from error
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def create_directory(
        self,
        connection: sqlite3.Connection,
        location: StorageLocation,
        parent_path: str,
        name: str,
    ) -> dict[str, object]:
        """Crée un dossier non existant sous le parent validé."""
        safe_name = self.validate_name(name)
        normalized_parent = self.normalize_relative_path(parent_path)
        parent = self.resolve_path(location.path, normalized_parent, allow_root=True)
        if not parent.is_dir():
            raise InvalidStoragePath("Le dossier parent n'existe pas.")

        relative_path = f"{normalized_parent}/{safe_name}" if normalized_parent else safe_name
        destination = self.resolve_path(location.path, relative_path, must_exist=False)
        try:
            with self._operation_lock:
                destination.mkdir()
                try:
                    with connection:
                        return self._metadata(connection, location, relative_path, destination)
                except Exception:
                    destination.rmdir()
                    raise
        except FileExistsError as error:
            raise StorageConflict("Un élément porte déjà ce nom.") from error
        except (OSError, sqlite3.Error) as error:
            raise StorageOperationFailed("Le dossier n'a pas pu être créé.") from error

    def download_file(
        self,
        connection: sqlite3.Connection,
        location: StorageLocation,
        relative_path: str,
    ) -> tuple[Path, dict[str, object]]:
        """Vérifie l'élément avant de renvoyer le chemin au seul serveur HTTP."""
        item = self.get_info(connection, location, relative_path)
        physical_path = self.resolve_path(location.path, str(item["path"]))
        if item["is_directory"]:
            raise InvalidStoragePath("Le téléchargement attend un fichier.")
        return physical_path, item

    def move_item(
        self,
        connection: sqlite3.Connection,
        location: StorageLocation,
        source_path: str,
        destination_directory_path: str,
        new_name: str | None = None,
    ) -> dict[str, object]:
        """Renomme ou déplace un élément sans remplacer la destination."""
        normalized_source = self.normalize_relative_path(source_path)
        normalized_destination_directory = self.normalize_relative_path(destination_directory_path)
        source = self.resolve_path(location.path, normalized_source)
        destination_directory = self.resolve_path(
            location.path,
            normalized_destination_directory,
            allow_root=True,
        )
        if not destination_directory.is_dir():
            raise InvalidStoragePath("Le dossier de destination n'existe pas.")
        if source.is_dir() and (
            normalized_destination_directory == normalized_source
            or normalized_destination_directory.startswith(normalized_source + "/")
        ):
            raise InvalidStoragePath("Un dossier ne peut pas être déplacé dans lui-même.")

        safe_name = self.validate_name(new_name) if new_name is not None else source.name
        new_relative_path = (
            f"{normalized_destination_directory}/{safe_name}"
            if normalized_destination_directory
            else safe_name
        )
        destination = self.resolve_path(
            location.path,
            new_relative_path,
            must_exist=False,
        )
        if destination.exists() or destination.is_symlink():
            raise StorageConflict("La destination existe déjà; aucun élément n'a été remplacé.")
        if destination == source:
            return self.get_info(connection, location, normalized_source)

        moved_as_link = source.is_file()
        try:
            with self._operation_lock:
                if moved_as_link:
                    # Créer le nom cible exclusivement avant de retirer la source.
                    os.link(source, destination)
                    try:
                        source.unlink()
                    except OSError:
                        destination.unlink(missing_ok=True)
                        raise
                else:
                    source.rename(destination)

                try:
                    with connection:
                        rows = connection.execute(
                            "SELECT relative_path FROM storage_entries WHERE storage_root = ?",
                            (location.storage_root,),
                        ).fetchall()
                        old_prefix = normalized_source + "/"
                        for row in rows:
                            old_path = row["relative_path"]
                            if old_path == normalized_source:
                                new_path = new_relative_path
                            elif old_path.startswith(old_prefix):
                                new_path = new_relative_path + old_path[len(normalized_source):]
                            else:
                                continue
                            connection.execute(
                                "UPDATE storage_entries SET relative_path = ?, name = ? "
                                "WHERE storage_root = ? AND relative_path = ?",
                                (new_path, Path(new_path).name, location.storage_root, old_path),
                            )
                            new_physical_path = self.resolve_path(location.path, new_path)
                            self._metadata(
                                connection,
                                location,
                                new_path,
                                new_physical_path,
                            )
                    return self.get_info(connection, location, new_relative_path)
                except Exception:
                    if moved_as_link:
                        os.link(destination, source)
                        destination.unlink()
                    else:
                        destination.rename(source)
                    raise
        except FileExistsError as error:
            raise StorageConflict("La destination existe déjà.") from error
        except (OSError, sqlite3.Error) as error:
            raise StorageOperationFailed("L'élément n'a pas pu être déplacé.") from error

    def delete_item(
        self,
        connection: sqlite3.Connection,
        location: StorageLocation,
        relative_path: str,
        *,
        recursive: bool = False,
    ) -> None:
        """Supprime un fichier ou un dossier; les dossiers non vides exigent confirmation."""
        normalized = self.normalize_relative_path(relative_path)
        physical_path = self.resolve_path(location.path, normalized)
        if physical_path.is_dir() and not recursive:
            try:
                if any(physical_path.iterdir()):
                    raise StorageConflict("Le dossier n'est pas vide; confirmez sa suppression récursive.")
            except OSError as error:
                raise StorageOperationFailed("Impossible de vérifier le contenu du dossier.") from error

        try:
            with self._operation_lock:
                if physical_path.is_dir():
                    if recursive:
                        shutil.rmtree(physical_path)
                    else:
                        physical_path.rmdir()
                else:
                    physical_path.unlink()
                try:
                    with connection:
                        rows = connection.execute(
                            "SELECT relative_path FROM storage_entries WHERE storage_root = ?",
                            (location.storage_root,),
                        ).fetchall()
                        prefix = normalized + "/"
                        for row in rows:
                            indexed_path = row["relative_path"]
                            if indexed_path == normalized or indexed_path.startswith(prefix):
                                connection.execute(
                                    "DELETE FROM storage_entries WHERE storage_root = ? AND relative_path = ?",
                                    (location.storage_root, indexed_path),
                                )
                except Exception:
                    raise
        except FileNotFoundError as error:
            raise StorageItemNotFound("Élément introuvable.") from error
        except OSError as error:
            raise StorageOperationFailed("L'élément n'a pas pu être supprimé.") from error
