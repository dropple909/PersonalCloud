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
La configuration initiale demande un identifiant et deux saisies masquées du
mot de passe choisi. Aucun compte ou mot de passe par défaut n’existe.

L’API et l’interface locale sont servies sur `http://127.0.0.1:8000`; le contrôle
de santé est `/api/v1/health`, l’authentification `/api/v1/auth/`, les fichiers
`/api/v1/files` et la documentation OpenAPI `/docs`.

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
