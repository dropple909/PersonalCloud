# Personal Cloud

Cloud personnel auto-hébergé, conçu pour conserver les fichiers localement et
appliquer les autorisations côté serveur.

> **État :** phases 1 à 3 alpha. Comptes, permissions individuelles, stockage,
> inscriptions modérées et panneau d'administration sont implémentés. Le bind
> reste limité à `127.0.0.1` par défaut; ne pas exposer à Internet.

## Prérequis

- Windows 10/11 pour les scripts `.bat`.
- Python 3.11 ou ultérieur.
- Aucun service Internet n’est nécessaire au fonctionnement prévu. L’installation
	initiale des dépendances Python peut nécessiter un accès à PyPI.

## Démarrage en développement

Depuis la racine `PersonalCloud` :

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Push-Location backend
..\.venv\Scripts\python.exe -m app.cli create-admin
Pop-Location
.\start.bat
```

Pour les tests de développement, installer aussi `backend\requirements-dev.txt`
puis lancer `.venv\Scripts\python.exe -m pytest tests\backend`.

Chaque installation issue d’une release contient automatiquement le premier
compte administrateur `Admin` avec le mot de passe `AdminServeur`. Ce mot de passe
est public et doit être changé immédiatement depuis le panneau d’administration
dès la première connexion. Le bootstrap ne recrée pas ni ne remplace un compte
lorsqu’une configuration existe déjà.

Chaque compte possède `users/<identifiant>/Documents`, `Images`, `Vidéos` et
`profile.json`. Le profil contient `username`, `role`, `display_name` et
`password`. Le mot de passe y est volontairement conservé en clair pour ce mode
local; il doit être considéré comme fortement sensible. N’exposez pas le dossier
`users/` sur un partage réseau ou Internet et changez les mots de passe après
chaque modification du fichier.

L’interface est servie sur l’adresse locale ou LAN configurée; la configuration
par défaut écoute sur toutes les interfaces locales via `0.0.0.0:8000`. Sur ce
PC serveur, utilisez `http://127.0.0.1:8000`. Depuis un autre PC du même réseau,
utilisez `http://ADRESSE_LAN_DU_SERVEUR:8000`, par exemple
`http://10.126.133.219:8000`; l’adresse IPv4 peut être retrouvée avec
`ipconfig`. Ne pas publier ce port sur Internet.

Le contrôle de santé est `/api/v1/health`, l’authentification `/api/v1/auth/`,
les fichiers `/api/v1/files` et la documentation OpenAPI `/docs`. Les téléversements
restent écrits uniquement dans `users/<compte>/` ou `shared/public/` sur le PC serveur;
le navigateur de l’autre PC ne crée pas de copie locale serveur.

## Organisation

- `backend/` : API FastAPI, authentification, comptes, permissions et stockage.
- `frontend/` : interface HTML/CSS/JavaScript reliée à l’API même-origin.
- `database/` : migrations et schémas versionnés; les bases runtime sont locales.
- `users/`, `shared/`, `logs/`, `backups/` : données runtime, jamais publiées.
- `installer/` : création du venv et installation des dépendances.
- `updater/` : emplacement préparé; mises à jour automatiques non implémentées.
- `docs/` : architecture, sécurité et procédures de développement.

Lire [docs/BACKEND-PHASE-1.md](docs/BACKEND-PHASE-1.md) pour le guide des
fichiers et des notions Python utilisées.
Lire [docs/STORAGE-PHASE-2.md](docs/STORAGE-PHASE-2.md) pour le stockage et ses
protections de chemins.
Lire [docs/ADMIN-PHASE-3.md](docs/ADMIN-PHASE-3.md) pour l'administration,
les permissions, les inscriptions et le parcours navigateur E2E.

Voir [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) pour les limites des modules
et les décisions de conception.

## Git et releases

Utiliser une branche courte par changement (`feat/...`, `fix/...`, `docs/...`) et
des commits au format `type: description`. Les versions suivent SemVer, avec des
préversions alpha/beta avant `1.0.0`. Ne jamais forcer l’ajout de données runtime.

Après avoir commité les fichiers d’une release, créer son ZIP de distribution :

```powershell
py -3 scripts\maintenance\build_release_zip.py --version 0.1.0-alpha.1
```

Le ZIP est construit depuis les fichiers suivis par Git et exclut explicitement
les comptes, profils, bases de données, journaux, sauvegardes et secrets locaux.
Ne pas joindre d’archive créée manuellement contenant des données runtime.

Consulter [docs/INSTALLATION.md](docs/INSTALLATION.md),
[docs/SECURITY.md](docs/SECURITY.md) et [CONTRIBUTING.md](CONTRIBUTING.md)
avant de préparer une installation ou une release.

La licence MIT est un choix provisoire; remplacer `[Nom du titulaire]` dans
`LICENSE` avant toute publication officielle.
