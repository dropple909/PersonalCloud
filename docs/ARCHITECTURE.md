# Architecture

## État actuel

Les phases 1 et 2 contiennent FastAPI, les migrations SQLite, les comptes,
sessions et permissions, le stockage local avec index de métadonnées et le
frontend relié sur la même origine. L'auto-update et les fonctions de partage
par lien restent à développer; `shared/public` est un espace commun lisible.

## Limites des composants

- `backend/app/` : API REST, validation des entrées, authentification et règles
	d’accès. Le serveur est l’autorité pour les permissions.
- `backend/app/database/` : connexions SQLite, migrations et bootstrap au
	démarrage.
- `backend/app/auth/` : hash Argon2id et sessions opaques persistées par hash.
- `backend/app/users/` : service des comptes, validations et archive logique.
- `backend/app/permissions/` : vérification des capacités avec refus par défaut.
- `backend/app/storage/` : fichiers sur disque, métadonnées SQLite et garde-fous
	de noms, chemins, tailles et collisions.
- `backend/app/api/routes/files.py` : API fichiers protégée par session et
	permission côté serveur.
- `frontend/` : `index.html`, `css/app.css` et `js/app.js` donnent accès au
	stockage via l'API même-origin. Le navigateur ne constitue jamais une
	frontière de sécurité et ne choisit pas les racines physiques.
- `database/` : migrations et schémas versionnés. Le fichier SQLite actif est une
	donnée locale et n’est pas conservé dans Git.
- `users/` : répertoires privés séparés par compte. Ils ne sont jamais inclus
	dans le dépôt ou les archives de distribution.
- `shared/public/` : espace explicitement partagé, distinct des espaces privés.
- `config/` : valeurs par défaut sans secret; les surcharges et secrets locaux
	sont ignorés par Git.
- `installer/` : interface de première installation; `updater/` reste réservé
	aux futures mises à jour automatiques.

## Flux prévu

Le navigateur envoie une requête à l'API versionnée. Le backend vérifie la
session, l'action et le périmètre, choisit lui-même la racine physique, valide
chaque segment du chemin, puis manipule le disque. SQLite conserve les
métadonnées et non les octets. L'upload est écrit en flux vers un fichier
temporaire dans le dossier cible avant création exclusive de sa destination.

## Choix de base

- Python avec FastAPI pour l’API HTTP asynchrone et son schéma OpenAPI.
- Frontend HTML/CSS/JavaScript sans accès direct à la base ni au système de
	fichiers.
- SQLite local, sans dépendance à un service distant; migrations versionnées.
- Stockage local sur disque, isolé par utilisateur; le partage nécessite une
	autorisation explicite.
- Interfaces modulaires organisées par responsabilité plutôt qu’un unique
	module applicatif.

## Données et déploiement

Les sources, migrations, exemples de configuration et documentation peuvent
être versionnés. Les fichiers de comptes (`account.json`, `profile.json`), les
bases SQLite, les clés, les logs, les sauvegardes et tout contenu utilisateur
ne le sont pas. Les dossiers runtime sont créés par l’installation ou le
serveur. Le serveur peut être lié à `0.0.0.0:8000` pour un réseau LAN de
confiance. Une exposition Internet nécessite une configuration et un contrôle
de sécurité dédiés. Chaque compte possède Documents, Images, Vidéos et son
fichier `profile.json` local.
