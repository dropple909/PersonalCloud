# Stockage, phase 2 : guide des fichiers

Cette phase stocke les octets sur disque et leur index dans SQLite. Les chemins
reçus du navigateur sont toujours relatifs; seule l'application choisit une
racine physique. Les tests emploient des dossiers temporaires, pas les fichiers
personnels du projet.

## Dépendance et configuration

- `backend/requirements.txt` ajoute `python-multipart`, le parseur des formulaires
  d'upload FastAPI.
- `backend/app/core/config.py` ajoute `shared_path` et
  `max_upload_size_bytes`, configurables par environnement. La limite est
  vérifiée avant parsing via `Content-Length` puis sur chaque bloc lu.
- `tests/backend/conftest.py` donne à chaque test une racine partagée et un
  quota temporaires.

## Schéma et racines

- `database/migrations/0002_file_storage.sql` crée `storage_entries`, index de
  métadonnées (racine logique, propriétaire, chemin relatif, taille, type, dates).
  Les octets de fichier ne sont jamais stockés dans SQLite. La même migration
  ajoute les capacités de lecture partagée aux comptes déjà présents.
- `backend/app/database/bootstrap.py` crée `shared/public/` avec les dossiers
  utilisateurs avant de servir des requêtes.
- `backend/app/users/service.py` ajoute `files:list_shared` et
  `files:read_shared` aux nouveaux comptes standards.

## Système de fichiers

- `backend/app/storage/__init__.py` déclare le paquet stockage.
- `backend/app/storage/service.py` définit `LocalStorage`, ses racines logiques,
  exceptions, validation des noms, confinement des chemins, indexation et
  opérations disque.
- `LocalStorage.validate_name()` valide un segment unique; `normalize_relative_path()`
  sépare les segments virtuels `/`. `resolve_path()` résout chaque composant sous
  la racine et refuse liens symboliques et chemins qui sortent.
- `upload_file()` lit par blocs de 64 Kio vers un fichier temporaire, s'arrête
  à la limite configurée puis crée la destination par lien exclusif. L'opération
  échoue si ce nom existe déjà; le temporaire est nettoyé dans `finally`.
- `move_item()` déplace fichier ou dossier dans la même racine et met à jour
  les chemins indexés dans une transaction. Une destination existante est
  refusée.
- `delete_item()` ne supprime pas un dossier non vide sauf demande récursive
  explicite. Le dossier racine ne peut pas être supprimé.
- `backend/app/users/filesystem.py` conserve la protection des racines : ACL
  Windows pour l'utilisateur système courant/SYSTEM/admins et mode POSIX `0700`.

`pathlib.Path` construit des chemins sans concaténer des chaînes dépendantes du
système. Les chemins internes utilisent `/` comme format logique; le service
les convertit ensuite au format Windows via `Path`. Les chemins physiques ne
sont pas retournés dans les réponses API.

## API et authentification

- `backend/app/api/dependencies.py` ajoute `get_storage()`, singleton partagé
  dans le processus; son verrou sérialise les mutations simultanées.
- `backend/app/api/routes/files.py` propose liste, info, upload, download,
  création, déplacement/renommage et suppression. Chaque opération vérifie la
  permission à partir de SQLite avant de sélectionner la racine. `owner` ne
  cible un autre compte que pour l'admin.
- L'upload reçoit `Request`, pas `File(...)` dans la signature : FastAPI résout
  ainsi session et permission avant que `request.form()` ne lise le multipart.
  Le parseur accepte un fichier au maximum.
- `FileResponse` envoie le contenu au navigateur avec un nom de téléchargement
  et `Cache-Control: private, no-store`; il ne place pas le chemin physique dans
  le JSON ou l'URL.
- `backend/app/main.py` monte les routes de fichiers et sert `frontend/` sur le
  même hôte local; les cookies s'appliquent ainsi sans CORS.

Les utilisateurs standards lisent `shared/public` mais n'y écrivent pas;
seul l'administrateur actif peut modifier le partage ou choisir un autre espace
personnel.

## Interface

- `frontend/index.html` ajoute le formulaire de connexion, la table et la grille,
  le sélecteur d'upload et les dialogues de dossier, déplacement et suppression.
- `frontend/css/app.css` adapte la barre d'outils, le tableau/grille, les
  dialogues et l'écran login aux largeurs desktop/mobile.
- `frontend/js/app.js` parle à l'API same-origin, utilise le cookie de session,
  recharge la liste après les modifications, fait la recherche visuelle et
  utilise `textContent` pour afficher les noms non fiables au lieu de les
  interpréter comme du HTML.

## Tests

- `tests/backend/test_storage_service.py` : opérations disque, limites, collisions,
  chemins invalides, métadonnées, déplacement et liens symboliques si Windows
  autorise leur création.
- `tests/backend/test_storage_api.py` : permissions par propriétaire, admin,
  espace partagé, upload anonyme, limites HTTP, routes réelles et service HTML.
- `tests/backend/test_database.py` vérifie la migration de comptes existants et
  la conservation des données après évolution du schéma.

Lancer toutes les vérifications avec
`.venv\\Scripts\\python.exe -m pytest tests\\backend -v`. Le test de symlink peut
être ignoré sous Windows si le compte ne possède pas le privilège de création;
les vérifications `..`, chemins absolus, noms Windows réservés et confinement
restent testées indépendamment.
