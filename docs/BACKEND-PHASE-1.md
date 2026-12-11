# Backend, phase 1 : guide des fichiers

Ce guide explique les fichiers ajoutés pour le backend, leur rôle et les notions
Python qu'ils utilisent. Les mots de passe présents dans les tests sont des
valeurs fictives; aucun compte par défaut n'est créé.

## Dépendances et configuration

- `backend/requirements.txt` : FastAPI déclare les routes HTTP, Uvicorn sert
  l'application ASGI et `argon2-cffi` calcule les empreintes des secrets.
- `backend/requirements-dev.txt` : inclut les dépendances runtime, pytest et
  `httpx2` pour le client de test Starlette récent. Les outils de test ne sont
  pas installés dans le runtime utilisateur.
- `backend/app/__init__.py` et les autres `__init__.py` : indiquent à Python
  que les dossiers sont des paquets importables. Les modules peuvent ainsi
  séparer leurs responsabilités et être importés explicitement.
- `backend/app/core/config.py` : `dataclass` est une classe de données légère;
  `Settings` regroupe des valeurs typées et immuables. Les variables
  `PERSONAL_CLOUD_*` peuvent remplacer les chemins et durées.

## SQLite et migrations

- `backend/app/database/connection.py` : `connect()` ouvre SQLite, crée le
  dossier parent, active WAL et les clés étrangères. Une `sqlite3.Connection`
  représente une connexion à une base.
- `backend/app/database/migrations.py` : parcourt les fichiers SQL ordonnés et
  applique chaque migration une seule fois. `with connection:` utilise le
  gestionnaire de contexte Python pour valider la transaction en cas de succès
  ou la faire annuler en cas d'exception.
- `backend/app/database/bootstrap.py` : prépare le dossier utilisateur et
  applique les migrations avant que le serveur accepte des requêtes.
- `database/migrations/0001_initial_schema.sql` : crée `users`, `permissions`,
  `sessions`, `settings` et `audit_logs`; `schema_migrations` est créée par le
  moteur de migration.

## Comptes, auth et permissions

- `backend/app/auth/passwords.py` : Argon2id ajoute un sel et calcule une
  empreinte coûteuse; `verify_password` compare sans récupérer le secret. Le
  hash factice sert à rendre les échecs de connexion plus uniformes.
- `backend/app/auth/sessions.py` : `secrets` génère un jeton opaque; seul son
  hash SHA-256 est stocké. Les fonctions créent, recherchent et révoquent une
  session.
- `backend/app/users/repository.py` : regroupe les requêtes SQL. Les paramètres
  `?` séparent les valeurs de la requête et évitent d'interpoler du texte fourni
  par un utilisateur dans SQL.
- `backend/app/users/filesystem.py` : crée les dossiers privés avec une ACL
  Windows limitée au compte courant, SYSTEM et administrateurs; sur POSIX,
  applique le mode `0700`. Les comptes système conservent l'accès de maintenance.
- `backend/app/users/service.py` : la classe `UserService` regroupe les règles
  métier de validation et de création. Les exceptions dédiées distinguent
  saisie invalide, doublon, compte absent et refus d'accès. Un compte supprimé
  est archivé logiquement pour conserver audit et fichiers.
- `backend/app/permissions/service.py` : `has_permission` vérifie le statut
  depuis SQLite et refuse toute capacité absente. `set_permission` écrit dans
  une transaction; la route doit autoriser son appelant avant de l'utiliser.

## API et outils

- `backend/app/api/dependencies.py` : les dépendances FastAPI (`Depends`)
  fournissent configuration, connexion et identité aux routes. Une fonction
  avec `yield` permet de fermer la connexion après la réponse.
- `backend/app/api/routes/health.py` : endpoints publics `/health` et `/info`.
- `backend/app/api/routes/auth.py` : modèles Pydantic valident la connexion;
  login, logout et `/me` utilisent le cookie de session HttpOnly.
- `backend/app/main.py` : `create_app()` est une factory qui accepte des
  paramètres différents dans les tests. Le `lifespan` prépare SQLite avant le
  trafic; le middleware ajoute des en-têtes HTTP défensifs.
- `backend/app/cli.py` : `getpass()` masque le secret saisi et le premier
  administrateur n'est accepté que sur une base sans compte. Aucun mot de passe
  n'est transmis en argument de commande ou écrit en clair.
- `pytest.ini` : configure les chemins de modules et de découverte de tests.

## Tests

- `tests/backend/conftest.py` : fixtures, c'est-à-dire des ressources préparées
  pour les tests. Chaque test reçoit une base et un dossier temporaires.
- `tests/backend/test_database.py` : connexions, clés étrangères et migrations.
- `tests/backend/test_users_and_permissions.py` : Argon2, comptes, droits,
  suspension, archivage et protection du dernier administrateur.
- `tests/backend/test_auth_api.py` : routes HTTP, cookie, erreurs de login et
  création initiale de l'administrateur.
- `tests/backend/test_release_package.py` : filtres de sécurité du ZIP existant.

Lancer les tests depuis la racine avec
`.venv\\Scripts\\python.exe -m pytest tests\\backend -v`. Le code utilise des
annotations de types, des docstrings, des exceptions dédiées et des noms
explicites pour rendre les contrats visibles dans l'éditeur. Les tests emploient
`assert` et des fixtures isolées pour vérifier les comportements sans toucher
aux données réelles.
