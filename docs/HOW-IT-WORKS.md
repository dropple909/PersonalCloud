# Fonctionnement prévu

## État actuel

FastAPI initialise SQLite et les migrations au démarrage. L'API expose santé,
informations, login/logout/me et opérations sur le stockage personnel/partagé.
L'administrateur initial est créé par `python -m app.cli create-admin`. Le
frontend statique est servi par le même hôte et communique avec l'API via cookie.
Les interfaces de gestion des comptes, partage par lien et administration
complète ne sont pas implémentées.

## Flux cible

1. `install.bat` prépare le venv et installe les dépendances runtime.
2. `python -m app.cli create-admin` demande le premier identifiant et un mot de
	passe choisi, puis crée son hash Argon2id et son dossier privé protégé.
3. Uvicorn démarre l'application; son lifespan applique les migrations avant
	d'accepter des requêtes. SQLite reste sous la racine locale.
4. Login vérifie Argon2id, génère un jeton de session opaque et ne stocke que
	son hash SHA-256. Le cookie HttpOnly est utilisé sur les routes privées.
5. `/auth/me` vérifie la session en base; logout la révoque. La suspension d'un
	compte invalide toutes ses sessions immédiatement.
6. Chaque route fichiers vérifie l'identité et la permission. Le serveur choisit
	la racine physique, canonicalise les segments, écrit les octets sur disque et
	met à jour seulement les métadonnées SQLite.
7. Le frontend recharge le dossier depuis l'API après upload, déplacement ou
	suppression; recherche et affichage grille/liste n'altèrent pas les droits.

Les workflows d'administration et partage par lien restent à développer.
