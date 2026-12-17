# Lot B : outil d'essai

Données inventées seulement. Dossier autonome, sans lien avec la page emploi.

## 1. Mise en ligne (une fois)
1. Fusionner le dossier `lot-b/` dans le dépôt GitHub choisi.
2. Scalingo : quitter l'essai gratuit, créer l'application d'essai **sans HDS**, la relier au dépôt.
3. Variables d'environnement, **avant** la première mise en ligne :

| Variable | Valeur | Rôle |
|---|---|---|
| `PROJECT_DIR` | `lot-b` | Dossier à mettre en ligne |
| `ESSAI_MOT_DE_PASSE` | 12 caractères au moins, choisi par Philippe | Sans elle, tout est fermé |
| `LECTURE` | `0`, puis `1` pour B1 à B3 | Lecture des plannings |
| `ALERTE_URL` | adresse d'un webhook, facultative | Reçoit les alertes de B5 |
| `FILS` | `2`, puis `4` à comparer | Nombre de calculs en parallèle |
| `IMAGE_JETONS` | vide ; `1300` en rattrapage de B1 | Image allégée, lecture plus rapide |

4. Mettre en ligne. Compter 15 à 25 minutes : la lecture est compilée et le modèle téléchargé (limite de Scalingo : 30 minutes, 2 Gio).
5. Ouvrir l'adresse. Nom d'utilisateur : n'importe lequel. Mot de passe : `ESSAI_MOT_DE_PASSE`.

## 2. Séance B1 à B3 (conteneur 2XL)
1. Passer le conteneur `web` en **2XL** et `LECTURE` à `1`.
2. Onglet Contrôles : attendre « Lecture des plannings : prête ».
3. **B1** : onglet Planning, `planning_01.jpg`, cadrer le titre et le tableau, Lire. Puis recommencer sans cadrer.
4. Plus de 3 minutes : mettre `IMAGE_JETONS` à `1300`, refaire. C'est l'essai de rattrapage, sans payer un 3XL. Toujours trop lent : arrêter B2.
5. **B2** : Contrôles, choisir les 10 plannings. La comparaison avec `attendu.csv` est automatique. Puis 3 plannings par l'onglet Planning, chronométrés contre la saisie à la main.
6. **B3** : Contrôles, envoyer `planning_TRACE-B3.jpg`, chercher les traces. Ne valider aucun passage.
   - Erreur : cocher « Couper le service pendant la lecture », envoyer, chercher, décocher.
   - Arrêt forcé : redémarrer l'application pendant la lecture, puis chercher.
   - Journaux : chercher « TRACE-B3 » et « Gwenaëlle » dans les journaux Scalingo.
7. « Copier le bilan », puis **repasser en M avec `LECTURE` à `0`**.

## 3. Séance B4 à B7 (conteneur M, `LECTURE` à `0`)
- **B4** : onglet Boîte. Cacher l'étiquette de la pharmacie.
- **B5** : Contrôles, « Essai du fichier tronqué ».
- **B6** : onglet Retour. **B7** : onglet Photos.
- « Copier le bilan » sur chaque téléphone, avant de recharger la page : les mesures ne sont pas gardées.

## 4. À savoir
- Le fichier de base est effacé à chaque redémarrage, la liste officielle est alors retéléchargée.
- Les fichiers d'un conteneur arrêté disparaissent avec lui : après un arrêt forcé, la recherche porte sur le nouveau conteneur.
- La mémoire d'un conteneur peut être déplacée en partie sur le disque de l'hébergeur (swap) : non vérifiable d'ici.
- B4, secours par photo (5 boîtes) : non construit, il dépend de B1.

## 5. Tests
`python3 tests/test_lot_b.py` (20 tests). `tests/e2e.py` : parcours complets dans un navigateur.

Composants : llama.cpp (MIT), LightOnOCR-2-1B (Apache 2.0), zxing-wasm (MIT), Flask et Gunicorn. Liste : Base de données publique des médicaments, Licence Ouverte.
