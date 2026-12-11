# Installation

## Prérequis

- Windows 10/11 pour les lanceurs `.bat`.
- Python 3.11 ou ultérieur, accessible par `py -3` ou `python`.
- Une connexion à PyPI uniquement pour installer les dépendances initiales.

## Installation de développement

À la racine du dépôt :

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Pour exécuter les tests de développement :

```powershell
.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.venv\Scripts\python.exe -m pytest tests\backend -v
```

Le script `install.bat` prépare le venv et installe les dépendances runtime.
Créer ensuite le premier administrateur :

```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m app.cli create-admin
Pop-Location
```

L'identifiant est saisi normalement; le mot de passe est demandé deux fois
dans une invite masquée. Il n'est jamais fourni en argument de commande. Le
bootstrap ne fonctionne que si aucun compte n'existe et ne crée aucun secret
par défaut.

## Démarrage

Lancer `start.bat`. Le backend est limité à `127.0.0.1:8000` par défaut. Le
contrôle de santé se trouve à `/api/v1/health`; `/docs` expose le schéma API de
développement. Utiliser `stop.bat` pour arrêter le processus serveur que le
projet a enregistré et identifié.

**Limite actuelle :** l’arrêt utilise une terminaison forcée du processus
Uvicorn identifié. SQLite utilise des transactions et WAL, mais remplacer cette
stratégie par un arrêt gracieux avant d'ajouter des écritures longues ou des
opérations de stockage fichier.

Le backend initialise SQLite et les migrations au démarrage. Les routes privées
requièrent une session. Ne pas exposer l'API sur un réseau non fiable : la
limitation des tentatives de connexion et les partages par lien ne sont pas
encore implémentés.

## Distribution

Une release doit être taguée après revue et tests. Depuis le commit/tag de la
release, exécuter `py -3 scripts\maintenance\build_release_zip.py --version
<version>`. Le script n’archive que les fichiers suivis et refuse les données
de comptes, profils, bases, logs, sauvegardes et secrets. Vérifier l’archive
avant de la joindre à une release GitHub.
