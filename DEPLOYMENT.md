# Mise en ligne de BarberPro sur Render

Le dépôt contient un Blueprint Render dans `render.yaml`. Il prépare un serveur Django, une base PostgreSQL et un disque persistant pour les logos et images des salons. Il ne crée pas de compte avec un mot de passe par défaut.

## Avant de créer les services

1. Pousse le dépôt sur GitHub avec les changements que tu veux publier. Ne pousse jamais ton fichier `.env` ni des clés API.
2. Crée un compte Render et ouvre **New + → Blueprint**.
3. Connecte le dépôt `AdamaProgrammeur/barber_pro` et choisis la branche à publier.
4. Examine les ressources et leur coût dans Render avant de cliquer sur **Apply**. Le Blueprint crée des ressources payantes pour garder les données et les fichiers des salons après redémarrage.

## Après le premier déploiement

1. Dans Render, ouvre le service `barberpro`, puis **Shell**.
2. Crée le compte administrateur de la plateforme :

   ```bash
   python manage.py createsuperuser
   ```

3. Ouvre `/admin/` avec ce compte. Tu pourras approuver les salons inscrits et activer leur accès.
4. Envoie aux salons l’adresse publique Render. Le responsable du salon choisit **Créer un compte**, renseigne les informations du salon, puis attend son approbation.
5. Après approbation, l’admin du salon peut créer les comptes réceptionnistes et coiffeurs, les services et les postes.

## Paiements mobiles

Le site est configuré en mode test PayDunya. Pour recevoir de vrais paiements, ajoute les clés de production dans les variables secrètes du service Render, configure une URL de rappel HTTPS qui correspond au domaine publié et active les moyens Orange Money Mali et Moov Mali dans ton compte PayDunya.

## Notes d’exploitation

- Le domaine `onrender.com` fournit HTTPS. Un nom de domaine personnalisé peut être ajouté depuis Render.
- La base PostgreSQL et le disque `/var/data` sont des services distincts ; conserve leurs sauvegardes.
- Ne réactive pas le mode démo avec des identifiants partagés sur le site public.
- N’utilise pas la base SQLite locale pour les données des salons en production.
