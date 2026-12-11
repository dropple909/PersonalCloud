# Base de données

## SQLite et migrations

SQLite est le stockage relationnel local; seul le backend ouvre la base.
`database/cloud.db` est créée au démarrage si nécessaire, avec WAL, clés
étrangères activées et attente limitée sur verrou.

Les migrations SQL versionnées se trouvent dans `database/migrations/`.
`schema_migrations` enregistre chaque version dans la même transaction que le
DDL; les migrations déjà appliquées ne sont donc pas rejouées au redémarrage.
Ajouter une migration `NNNN_description.sql` pour chaque changement de schéma,
sans réécrire celles déjà appliquées.

## Tables

- `users` : identifiant, nom affiché, hash Argon2id, statut admin/actif et dates.
- `permissions` : capacités par utilisateur, accordées ou retirées.
- `sessions` : hash SHA-256 du jeton et dates de création, expiration, révocation.
- `settings` : paires clé/valeur non sensibles.
- `audit_logs` : acteur, événement, cible et détails non sensibles.
- `storage_entries` : index de fichiers/dossiers, racine logique, propriétaire,
  chemin relatif, taille, type et dates. Le contenu binaire reste sur disque.
- `schema_migrations` : versions et dates de migrations appliquées.

`0002_file_storage.sql` ajoute `storage_entries` et les permissions de lecture
du partage public aux comptes existants. Les noms de chemins stockés sont
relatifs à une racine logique (`user:<id>` ou `shared:public`); ils ne sont pas
des chemins absolus du système.

Les écritures métier connexes utilisent des transactions. Ne jamais copier une
base active pour la sauvegarder; utiliser l'API de backup SQLite et tester la
restauration. Les fichiers de base restent exclus de Git et des ZIP.
