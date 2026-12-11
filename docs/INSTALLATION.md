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

Le script `install.bat` prépare le venv, installe les dépendances runtime puis
crée automatiquement le premier administrateur avec l'identifiant public `Admin`
et le mot de passe public `AdminServeur`. Changez immédiatement ce mot de passe
après la première connexion depuis l'administration. La création automatique
est exécutée une seule fois; les installations ultérieures conservent les comptes
existants.

Pour créer manuellement un administrateur choisi sur une installation sans
compte initial :

```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m app.cli create-admin
Pop-Location
```

L'identifiant est saisi normalement; le mot de passe est demandé deux fois
dans une invite masquée. Il n'est jamais fourni en argument de commande. Le
bootstrap ne fonctionne que si aucun compte n'existe et ne crée aucun secret
par défaut.

Pour importer un profil administrateur local déjà placé dans
`users/<identifiant>/profile.json`, utiliser :

```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m app.cli import-profile --username <identifiant>
Pop-Location
```

Le JSON doit être temporairement composé de `username`, `password` et `role`
avec `role: "admin"`. L'import vérifie qu'aucun compte n'existe déjà, crée
l'empreinte Argon2 dans SQLite puis retire immédiatement `password` du JSON.
Le fichier résultant conserve uniquement les métadonnées publiques du profil.

## Démarrage

Lancer `start.bat`. Le backend est limité à `127.0.0.1:8000` par défaut. Le
contrôle de santé se trouve à `/api/v1/health`; `/docs` expose le schéma API de
développement. Le lanceur confirme les routes de santé et d'identité avant
d'annoncer le démarrage. Il refuse le port s'il est déjà utilisé par une autre
application, au lieu de déclarer un faux démarrage. Utiliser `stop.bat` pour
arrêter le processus serveur que le projet a enregistré et identifié.

Si une page affiche `Cannot GET /api/v1/auth/me`, le navigateur a reçu une
réponse d'un serveur qui n'est pas l'API Personal Cloud. Fermer l'application
qui occupe le port, vérifier `config/server.json`, puis relancer `start.bat`.
L'interface ne réaffiche plus le HTML brut d'un mauvais serveur : elle indique
que la réponse API est inattendue. Dans FastAPI, les routes `/api/v1/...`
inconnues retournent explicitement un 404 JSON et ne retombent pas sur le
frontend statique.

**Limite actuelle :** l’arrêt utilise une terminaison forcée du processus
Uvicorn identifié. SQLite utilise des transactions et WAL, mais remplacer cette
stratégie par un arrêt gracieux avant d'ajouter des écritures longues ou des
opérations de stockage fichier.

Le backend initialise SQLite et les migrations au démarrage. Les routes privées
requièrent une session. Les tentatives de connexion sont limitées côté backend.
Les partages par lien ne sont pas implémentés. Ne pas exposer l'API sur un
réseau non fiable; un accès LAN doit rester derrière le pare-feu local et un
réseau de confiance.

## Distribution

Une release doit être taguée après revue et tests. Depuis le commit/tag de la
release, exécuter `py -3 scripts\maintenance\build_release_zip.py --version
<version>`. Le script n’archive que les fichiers suivis et refuse les données
de comptes, profils, bases, logs, sauvegardes et secrets. Vérifier l’archive
avant de la joindre à une release GitHub.
