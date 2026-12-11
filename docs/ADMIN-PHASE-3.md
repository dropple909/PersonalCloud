# Administration et gestion des comptes : phase 3

Cette phase complète le cloud par une administration locale. Elle s'appuie sur
les comptes, les migrations SQLite, les permissions et le service de stockage
des phases précédentes; elle ne remplace ni les fichiers utilisateurs ni leurs
dossiers disque.

## Comptes utilisateurs

`GET /api/v1/admin/users` retourne les comptes et leurs métadonnées : date de
création, dernière connexion, état d'approbation, rôle, activité et taille réelle
du dossier. Le calcul du stockage ignore les liens symboliques et les fichiers
illisibles. Les chemins physiques ne sont jamais inclus dans la réponse.

`POST /api/v1/admin/users` crée un compte; `PATCH /users/{id}` modifie le nom,
le mot de passe ou le rôle; `POST /users/{id}/status` suspend ou réactive le
compte; `DELETE /users/{id}` l'archive en conservant ses fichiers. Un mot de
passe est toujours haché avec Argon2id. Les modifications de mot de passe ou la
suspension révoquent les sessions existantes. La règle du dernier administrateur
actif est vérifiée dans le service utilisateur, pas seulement dans l'interface.

Les dates et l'usage des fichiers proviennent respectivement de la base et des
répertoires gérés par `LocalStorage`. Un compte archivé n'est pas réutilisable
pour se connecter, et son identifiant reste réservé pour éviter une collision
avec des données conservées sur disque.

## Permissions individuelles

`GET /api/v1/admin/permissions/catalog` expose le catalogue de capacités
connues. `GET` et `PUT /api/v1/admin/users/{id}/permissions` consultent ou
remplacent les capacités d'un compte standard. Les permissions ne sont pas un
ensemble de trois rôles fixes : elles se combinent par utilisateur. Le catalogue
actuel distingue lecture, envoi/création, modification et suppression dans les
espaces personnels et partagés.

Les noms inconnus sont refusés. Les administrateurs actifs possèdent les
capacités d'administration et ne reçoivent pas de liste de permissions
particulière. Les routes de fichiers appellent `has_permission()` côté serveur
pour chaque opération; masquer ou modifier un contrôle HTML n'accorde donc
aucun accès.

## Journal d'audit et sécurité

Les opérations sensibles écrivent un événement dans `audit_logs` : création,
modification, suspension/réactivation, archivage, décision d'inscription,
permissions et réglages. Le journal conserve l'acteur, la cible, la date et des
détails contrôlés; il ne contient ni mot de passe, ni jeton, ni contenu de fichier.
`GET /api/v1/admin/audit` ne répond qu'à un administrateur actif.

La dépendance `get_current_admin` relit l'état du compte en base sur chaque
requête admin. Un rôle présent dans le navigateur ou un cookie sans session
valide ne suffit pas. Les connexions subissent un plafond de cinq échecs par
fenêtre de quinze minutes, avec blocage temporaire. Seuls des condensats SHA-256
des clés de limitation sont stockés, pas l'adresse IP ni l'identifiant brut.

## Inscriptions

Le mode est stocké dans `settings.signup_mode` et modifié depuis Paramètres :

- `disabled` : aucune nouvelle inscription (valeur par défaut).
- `free` : inscription libre; le compte est actif après création.
- `admin_approval` : le compte est créé en attente, sans accès avant décision.

`POST /api/v1/auth/register` applique le réglage côté serveur. Un administrateur
peut approuver ou refuser une demande depuis Utilisateurs. La page de connexion
et d'inscription est servie par la même origine que l'API; en mode LAN, les
clients du réseau local peuvent l'ouvrir à l'adresse du serveur.

## Panneau et réglages

Le panneau d'administration de `frontend/index.html` utilise l'API existante et
la feuille `frontend/css/app.css`. Il regroupe le tableau de bord, les comptes,
les permissions, le stockage, les paramètres, l'audit, l'état et la version.
Les écrans et tableaux se replient sur petit écran; aucune opération n'est
considérée autorisée par le seul fait que son bouton soit visible.

Les paramètres modifiables sont le mode d'inscription et la taille maximale
d'upload. La limite choisie s'applique sans redémarrage. L'état indique l'adresse
et le port d'écoute configurés, ainsi que la version applicative.

## Migration et données

`database/migrations/0003_administration.sql` est additive : elle ajoute la
dernière connexion, l'état d'approbation, la table de limitation et le réglage
d'inscription sans recréer les utilisateurs ou leurs fichiers. Le démarrage
applique automatiquement les migrations non exécutées. Le schéma SQLite ne
permet pas toujours un retour arrière sûr après ajout de colonnes; il faut faire
une sauvegarde de la base avant toute évolution. La suppression d'un compte est
un archivage logique et ne purge pas son espace.

## Accès réseau local

Le lancement reste lié à `127.0.0.1:8000` par défaut. Pour rendre l'interface
accessible sur un réseau de confiance, éditer `config/server.json`, par exemple :

```json
{
  "host": "0.0.0.0",
  "port": 8000,
  "log_level": "info"
}
```

Redémarrer le serveur et autoriser le port uniquement sur le profil privé du
pare-feu Windows. Le panneau refuse les adresses publiques; ne pas exposer ce
serveur directement à Internet. En accès HTTP local, le cookie `Secure` reste
désactivé; un déploiement derrière HTTPS doit activer
`PERSONAL_CLOUD_COOKIE_SECURE=true` et utiliser un proxy correctement configuré.

## Vérification

Installer les dépendances de développement puis le navigateur Playwright :

```powershell
.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.venv\Scripts\python.exe -m playwright install chromium
.venv\Scripts\python.exe -m pytest
```

Les tests API utilisent des bases et des répertoires temporaires. Le test E2E
lance une application locale isolée, crée un administrateur et un membre de
démonstration dans le dossier temporaire, puis vérifie la connexion, la navigation
admin et l'éditeur de permissions dans Chromium. Il n'accède pas à la base runtime
`database/cloud.db` ni aux profils du projet.
