# Configuration

Les fichiers présents dans `config/` sont des modèles publics, pas des fichiers
secrets. Le lanceur lit `server.json`; les fichiers `permissions.json` et
`settings.json` restent des exemples et ne sont pas chargés automatiquement.
Le bind par défaut demeure `127.0.0.1:8000`.

## Variables utilisées

- `PERSONAL_CLOUD_DATABASE` : chemin de la base SQLite, par défaut
	`database/cloud.db`.
- `PERSONAL_CLOUD_USERS_PATH` : répertoire racine des dossiers privés, par
	défaut `users/`.
- `PERSONAL_CLOUD_SHARED_PATH` : racine physique de l'espace partagé, par
	défaut `shared/public/`.
- `PERSONAL_CLOUD_MAX_UPLOAD_BYTES` : taille maximale d'un upload, par défaut
	25 Mio; valeurs permises de 1 octet à 2 Gio.
- `PERSONAL_CLOUD_MIGRATIONS_PATH` : migrations SQLite, par défaut
	`database/migrations/`.
- `PERSONAL_CLOUD_SESSION_TTL` : durée de session en secondes, minimum 60;
	valeur par défaut 43200 (12 heures).
- `PERSONAL_CLOUD_SESSION_COOKIE` : nom du cookie, par défaut
	`personal_cloud_session`.
- `PERSONAL_CLOUD_COOKIE_SECURE` : mettre `true` derrière HTTPS pour demander
	un cookie `Secure`; désactivé par défaut pour le HTTP local.
- `PERSONAL_CLOUD_BIND_ADDRESS` et `PERSONAL_CLOUD_SERVER_PORT` : valeurs
	transmises par le lanceur depuis `server.json` à l'application.

- `server.json` : adresse de liaison, port et niveau de journalisation du lanceur.
	Pour un accès au réseau local, utiliser `0.0.0.0` ou une IP privée puis
	redémarrer le serveur. Les adresses publiques sont refusées. Autoriser le port
	choisi dans le pare-feu Windows uniquement sur le profil réseau privé; ne pas
	exposer le serveur directement à Internet.
- `permissions.json` : modèle de rôles/capacités, non chargé automatiquement.
- `settings.json` : préférences non sensibles, non chargées automatiquement.

Les secrets, paramètres propres à une machine et clés seront fournis par
variables d’environnement ou fichiers locaux ignorés (`*.local.json`,
`secrets.json`, `.env`). Ne jamais commiter un secret, même temporaire. Ajouter
un exemple uniquement avec des valeurs fictives et non sensibles. Le mot de passe administrateur n'est jamais ajouté aux fichiers de configuration:
il est demandé et hashé séparément lors du bootstrap, puis stocké uniquement
comme empreinte Argon2id dans SQLite.
Les fichiers JSON doivent rester UTF-8 et respecter leur schéma documenté. Les
changements de structure de configuration nécessitent une mise à jour de la
documentation et une validation à l’entrée du programme.
