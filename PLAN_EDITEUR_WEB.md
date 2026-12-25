# Super Spike V'Ball — étude de faisabilité de l'éditeur Web

## Conclusion

Un éditeur statique HTML/TypeScript publié sur GitHub Pages, inspiré du fonctionnement du site de l'auteur (https://pomercier.github.io/mario-4p-nes/), est techniquement très faisable. Il accepte une ROM originale fournie localement et travaille entièrement dans le navigateur, sans serveur, compte, transfert ou publication de ROM. Le modèle doit être un éditeur à données, pas seulement un patcher binaire fixe.

Aucune page n'est déployée au Gate 2. Cette étude n'entre pas dans la phase 3 de remplacement de carte.

## Interface recommandée

1. Accueil, drag-and-drop de la ROM, vérification SHA-256 48f3ebb95f2436b9ba9f50ab4fe9d3509409f38727a56e6e4f376ce2f03849f9 et en-tête MMC3.
2. Onglet Équipes : 4 duos, 50 affiliations d'États, 7 adversaires mondiaux, 57 abréviations, aperçu en tuiles et contraintes instantanées. Les cinq adversaires américains et l'exercice sont des affiliations liées, pas des doublons.
3. Onglet Terrains : neuf cartes de sélection, dont Hawaii partagé par cinq stages; champs pour les six véritables noms de lieu, liens explicites vers les équipes pour les matchs spéciaux. Décor panoramique 512×240, vue réelle 392×240, simulation de caméra 0–136, zoom pixel art, masque des 522 cellules décoratives.
4. Onglet Graphiques : import PNG/JPEG/WebP local, recadrage, glisser/déposer, grille de tuiles 8×8 et d'attributs 16×16, palette NES, aperçu source/conversion, gomme et dessin, budget de tuiles et budget RLE; export PNG modèle. Mode Tile Swap et mode Nametable contraint. Les portraits, enseignes, illustrations et cartes feront l'objet de manifestes dédiés après vérification des partages CHR, sans éditer silencieusement des ressources non cartographiées.
5. Onglet Carte : phase 3 requise pour carte et coordonnées interactives; verrouiller tant que les zones/pointeurs ne sont pas prouvés.
6. Projet JSON sauvegardable/rechargeable, réinitialisation, undo/redo, rapport diff, construction et téléchargement IPS/BPS, et ROM personnelle générée localement.

## Conversion d'une image

- Redimensionner/recentrer, conserver l'aspect voulu, convertir en 512×240.
- Appliquer le masque éditable, rendre le reste transparent; l'utilisateur choisit sa région.
- Par bloc 16×16, sélectionner l'une des quatre sous-palettes de 3 couleurs + fond global; si l'attribut est partagé avec une zone protégée, conserver sa palette.
- Pour chaque tuile 8×8, réduire les couleurs au jeu autorisé, dédupliquer les motifs, réutiliser les motifs existants et les tuiles réservées. Encodage 16 octets 2bpp.
- Recomprimer chaque segment de données à longueur identique, vérifier la décompression et attribuer les plages modifiées. Si le budget est dépassé, afficher le nombre de motifs ou flux problématiques et proposer réduction de détail, regroupement de tuiles, petite région ou Tile Swap. Aucune garantie qu'une photo arbitraire de 512×240 tienne.
- Palettes globales : seules 4 entrées prouvées sûres au Gate 2 (Chicago et Los Angeles), les autres sont partagées avec les éléments protégés. Les attributs des 121 quadrants entièrement décoratifs par terrain restent ajustables dans le mode Nametable si la compression le permet. Les quatre variantes de Las Vegas sont documentées mais verrouillées.

## Architecture

- TypeScript modulaire : parser iNES, SHA-256 Web Crypto, vérification d'ancres et limites, RLE court/étendu, CHR 2bpp, palettes, raster Canvas, encodeur IPS. Worker pour conversion/optimisation et compression (éviter blocage UI).
- Manifestes publics minimaux : offsets, tailles, limites, groupes partagés, masques générés par coordonnées, SHA-256 des plages. Les fichiers locaux actuels contiennent aussi des octets et références dérivés de la ROM : ne pas les publier tels quels. Extraire et décoder les octets et afficher les visuels exclusivement depuis le fichier local fourni par l'utilisateur. Ne pas publier la ROM, ses dumps, captures/tiles originaux, ou des assets de jeu reconstruits.
- Export uniquement vers le navigateur par Blob; aucune collecte de ROM ni upload. Sauvegarde de projet (modifications originales du visiteur + métadonnées, pas de ROM). Aucune authentification requise.
- Le moteur Python et les preuves FCEUX sont références : comparer byte-for-byte les sorties du navigateur pour les mêmes entrées, suite de tests de fixtures (dont erreurs et bornes), FCEUX local hors navigateur pour validation finale. Intégration optionnelle d'un émulateur libre dans un second temps, non nécessaire à l'éditeur.

## Estimation de développement après Gate 3

Estimations indicatives, pour une version bien testée sur ce seul SHA-256 :

| Lot | Temps estimatif | Condition |
|---|---:|---|
| Base Web + import ROM + vérification + noms | 4–8 h | Gates 0/1 |
| Terrains, palettes, planches et aperçus interactifs | 5–10 h | Gate 2 |
| Import images, contraintes 2bpp/RLE, optimisation | 8–15 h | Gate 2 + tests diversité |
| Carte et illustrations/portraits additionnels | 6–15 h | Gate 3 + preuve des ressources exclusives |
| UX projet, export patch, régressions et publication | 4–8 h | Tests Web/Python/FCEUX |
| Total indicatif | 27–56 h | Variable selon ambitions artistiques |

Le point difficile est la quantité de graphisme arbitraire compatible avec le budget de tuiles et de flux PRG. L'hébergement statique n'est pas un obstacle. Recommandation : terminer Gate 3, stabiliser les manifestes, puis implémenter le cœur Web; éviter les doubles développements.


## Mise à jour au Gate 3

V0.3 locale implémentée dans `web_editor/`, avec réutilisation du moteur Python pour éviter le double développement. Lancement `./launch_editor.sh`. Les douze groupes carte/portraits/illustrations sont validés; l'accès CHR expert couvre 8 192 tuiles. La version publique statique reste un futur lot. Rapport : `RAPPORT_PHASE_3.md`.
