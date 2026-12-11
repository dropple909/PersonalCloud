# API REST

## Version et schéma

Toutes les routes sont sous `/api/v1`. FastAPI publie OpenAPI à `/openapi.json`
et `/docs`. Les données sont validées par Pydantic; les champs inconnus de la
connexion sont refusés.

## Routes disponibles

| Méthode | Route | Accès | Fonction |
| --- | --- | --- | --- |
| `GET` | `/api/v1/health` | Public | Vérifie API et SQLite |
| `GET` | `/api/v1/info` | Public | Renvoie nom et version |
| `POST` | `/api/v1/auth/login` | Public | Valide les identifiants et pose le cookie de session |
| `POST` | `/api/v1/auth/logout` | Idempotent | Révoque la session présente et efface le cookie |
| `GET` | `/api/v1/auth/me` | Session requise | Renvoie le profil public courant |
| `GET` | `/api/v1/files` | Session + permission list | Liste un dossier avec `scope`, `path` et éventuellement `owner` |
| `GET` | `/api/v1/files/info` | Session + permission read | Renvoie taille, type et dates |
| `GET` | `/api/v1/files/download` | Session + permission read | Télécharge un fichier |
| `POST` | `/api/v1/files/upload` | Session + permission create | Upload multipart d'un fichier |
| `POST` | `/api/v1/files/folders` | Session + permission create | Crée un dossier |
| `PATCH` | `/api/v1/files/items` | Session + permission update | Renomme ou déplace un élément |
| `DELETE` | `/api/v1/files/items` | Session + permission delete | Supprime un fichier ou un dossier |

Le cookie `personal_cloud_session` est `HttpOnly`, `SameSite=Strict` et limité
à `/api/v1`. Sa durée, son nom et son attribut `Secure` sont configurables par
variables d'environnement. `POST /logout` répond `204` même sans session.
Les erreurs de connexion renvoient le même `401` et le même texte pour un
utilisateur inconnu et un mot de passe incorrect.

## Stockage

Les paramètres `scope=personal|shared`, `path` et `owner` sont des identifiants
logiques, jamais des chemins physiques. `owner` ne peut désigner qu'un autre
compte lorsqu'un administrateur est connecté. Les utilisateurs standards ont
lecture/liste sur `shared`, mais écriture réservée à l'administrateur.

Les uploads exigent `Content-Length`, sont limités par
`PERSONAL_CLOUD_MAX_UPLOAD_BYTES`, n'acceptent qu'un fichier par requête et
refusent les collisions. Les erreurs utilisent `400` (chemin/nom invalide),
`401` (session), `403` (permission), `404` (absent), `409` (collision/dossier
non vide) et `413` (taille dépassée). Les réponses ne contiennent jamais de
chemin serveur.

Les opérations CRUD de comptes restent disponibles comme services Python et
ne sont pas exposées par une API publique.
