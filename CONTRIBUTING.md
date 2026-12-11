# Contribuer

## Changements

- Créer une branche depuis `main` : `feat/<sujet>`, `fix/<sujet>` ou
  `docs/<sujet>`.
- Garder les commits ciblés et utiliser un sujet concis, par exemple
  `docs: documenter les migrations SQLite`.
- Ouvrir une pull request vers `main`, décrire le comportement et les risques,
  lier l’issue correspondante et indiquer les vérifications exécutées.
- Ne pas inclure de compte, profil, base de données, log, sauvegarde, secret,
  clé privée ou fichier personnel. Ne jamais contourner `.gitignore` avec
  `git add -f` pour ces données.
- Pour tout changement d’accès aux fichiers ou permissions, ajouter des tests
  couvrant au minimum l’anonyme, le propriétaire, un autre utilisateur et
  l’administrateur.

## Versions et releases

Les versions suivent SemVer (`MAJOR.MINOR.PATCH`) avec des suffixes de
préversion pendant le développement. Les releases sont taguées `vX.Y.Z` après
revue, tests et mise à jour de `CHANGELOG.md`. Construire les ZIP avec
`scripts/maintenance/build_release_zip.py`; ne pas téléverser une archive
assemblée manuellement depuis un profil de développeur.

## Signalement

Utiliser les modèles d’issues pour les défauts et propositions. Ne pas publier
de secrets, données personnelles ou détails exploitables d’une vulnérabilité;
les problèmes de sécurité doivent être signalés en privé aux mainteneurs.