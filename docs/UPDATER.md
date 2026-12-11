# Gestionnaire de mises à jour

## État

`updater/` contient actuellement des fichiers placeholder. Aucun téléchargement,
remplacement de fichiers, sauvegarde automatique ou rollback n’est réalisé.
`update.bat` ne doit donc pas être présenté comme un mécanisme de mise à jour
opérationnel.

## Procédure cible

1. Récupérer les métadonnées d’une release versionnée depuis une source
	configurée et authentifiée.
2. Vérifier signature et intégrité avant extraction; rejeter les chemins
	d’archive sortant de la destination et les fichiers inattendus.
3. Créer une sauvegarde vérifiée du code remplaçable et une sauvegarde
	cohérente de la base; ne jamais écraser `users/`, `shared/`, `backups/` ou la
	configuration locale.
4. Installer dans une zone temporaire, exécuter les migrations compatibles,
	puis basculer atomiquement lorsque possible.
5. Vérifier le démarrage et revenir à la version précédente en cas d’échec.
6. Consigner le résultat sans écrire de secret ou de contenu utilisateur dans
	les logs.

Les ZIP de distribution sont construits depuis les fichiers suivis par Git via
`scripts/maintenance/build_release_zip.py`. Le script exclut les données de
comptes, profils, bases, sauvegardes, logs, fichiers locaux et secrets. Ne pas
développer l’auto-update avant d’avoir des tests de restauration et une
validation cryptographique définie.
