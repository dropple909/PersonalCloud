# Permissions

## Principes

`has_permission` est l'autorité côté serveur. Les capacités absentes sont
refusées. Un administrateur actif possède toutes les capacités; un compte
suspendu ou archivé n'en possède aucune.

Les comptes standards reçoivent à leur création les capacités `files:*_own`
déclarées dans `UserService`, plus `files:list_shared` et `files:read_shared`.
Ils ne peuvent pas écrire dans `shared/public`. Les permissions sont enregistrées
dans la table `permissions`; `set_permission` peut en ajouter ou en révoquer.
Son appelant doit être autorisé avant son utilisation.

Chaque route de stockage vérifie le compte, la capacité et la racine logique
côté backend. Un utilisateur standard ne peut cibler que son propre espace;
seul un administrateur actif peut fournir le nom d'un autre propriétaire.
L'interface ne peut pas attribuer de droits.

La suspension révoque les sessions. Le dernier administrateur actif ne peut
pas être suspendu ni supprimé.
