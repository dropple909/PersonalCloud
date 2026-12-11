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
