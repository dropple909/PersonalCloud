# Sécurité

## Garanties de la phase 1

- Les mots de passe utilisent Argon2id et ne sont jamais enregistrés en clair.
- Les sessions sont des jetons opaques générés par un générateur
	cryptographique. Seul leur SHA-256 est stocké dans SQLite.
- Le cookie est `HttpOnly`, `SameSite=Strict`, limité à `/api/v1`; son attribut
	`Secure` peut être activé avec `PERSONAL_CLOUD_COOKIE_SECURE=true` derrière
	HTTPS.
- Les échecs de connexion utilisent le même code et le même message pour un
	compte inconnu ou un secret erroné. Un hash factice Argon2 réduit l'écart de
	temps de calcul pour un compte inexistant.
- Les permissions sont vérifiées côté serveur et refusées par défaut. Un
	compte suspendu ou archivé n'a aucun accès; l'administrateur actif possède
	toutes les capacités.
- La suspension révoque les sessions. La suppression de compte est un
	archivage logique et ne supprime pas le dossier de l'utilisateur.
- La base, les profils et fichiers utilisateurs, les logs et sauvegardes sont
	exclus de Git.
- Les réponses HTTP ajoutent une politique de contenu restrictive, notamment
	`frame-ancestors 'none'`, `base-uri 'none'` et les ressources limitées à
	l'origine même.
- Chaque dossier personnel est créé avec une ACL Windows privée (compte
	courant, SYSTEM et administrateurs) ou mode POSIX `0700`.
- Les noms de chemins sont des chemins logiques relatifs. Les segments `..`,
	chemins absolus, séparateurs Windows transmis comme chemin API, noms réservés,
	liens symboliques et caractères de contrôle sont refusés.
- L'upload se fait par blocs dans un temporaire du même dossier, applique une
	limite de taille et crée la destination sans remplacement. Les erreurs
	n'exposent pas de chemin physique.
- Les opérations sur fichiers vérifient la permission côté backend. Les
	utilisateurs ne peuvent accéder qu'à leur racine; l'admin actif peut viser
	un propriétaire précis. `shared/public` est un périmètre séparé, en lecture
	pour les membres et en écriture pour l'admin.
- Les fichiers binaires restent sur disque; SQLite ne conserve que l'index et
	les métadonnées.

## Limites avant exposition réseau

- L'API reste liée à `127.0.0.1`. Ne pas la lier à une adresse publique.
- Le cookie `Secure` est désactivé par défaut pour le HTTP local; activer TLS
	et ce paramètre avant un déploiement distant.
- La limitation des tentatives et le nettoyage des sessions expirées sont
	implémentés. La rotation périodique des sessions et la récupération de compte
	restent à ajouter avant une mise en production distante.
- La suppression récursive d'un dossier est définitive; l'interface demande une
	confirmation explicite et l'API renvoie `409` si elle manque.
- L'index de métadonnées est rafraîchi lors de la navigation. Les modifications
	directes du disque par un administrateur système ne passent pas par l'audit API.
- Le lanceur d'arrêt termine encore le processus de manière forcée. SQLite
	utilise des transactions/WAL; ajouter un arrêt gracieux avant d'introduire
	des écritures longues ou du stockage fichier.
- Ne jamais journaliser un mot de passe, un jeton, une clé ou le contenu d'un
	fichier. Dans ce projet local, `users/<identifiant>/profile.json` conserve
	le mot de passe en clair pour les installations approuvées sur réseau privé;
	ce fichier ne doit jamais être partagé, exposé sur Internet ou ajouté à Git.

Toute vulnérabilité doit être signalée de façon privée au mainteneur avant
publication d’un détail exploitable.
