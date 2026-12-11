# Changelog

Les changements notables sont consignés ici. Le format suit Keep a Changelog;
les versions publiées suivent Semantic Versioning.

## Unreleased

### Added
- API FastAPI modulaire avec santé, informations, connexion, déconnexion et identité.
- Migrations SQLite transactionnelles pour utilisateurs, permissions, sessions,
	paramètres et journal d'audit.
- Comptes locaux avec hash Argon2id, dossiers privés, suspension et archivage contrôlés.
- Configuration initiale interactive pour créer le premier administrateur.
- Tests isolés couvrant SQLite, authentification, comptes, permissions et packaging.
- Stockage disque personnel et partagé avec métadonnées SQLite et API de fichiers.
- Interface HTML/CSS/JavaScript connectée : navigation, upload, grille et dialogues.

### Security
- Les mots de passe et jetons de session bruts ne sont jamais persistés.
- Validation de chemins, refus des liens symboliques, limites d'upload et absence
	d'écrasement par défaut.
- Exclusion Git des données personnelles et bases runtime maintenue.
- Import local d'un profil administrateur vers une empreinte Argon2 dans SQLite,
	avec retrait immédiat du mot de passe clair du JSON.
- Les métadonnées `profile.json` et `account.json` sont masquées du stockage
	utilisateur et refusées par les opérations de fichiers.
- Les réponses d'erreur HTML d'un serveur tiers ne sont plus affichées dans
	l'interface; les routes API inconnues ont un 404 JSON explicite.
- Le lanceur confirme l'identité de Personal Cloud et refuse un port occupé
	par une autre application.
