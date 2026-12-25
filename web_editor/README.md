# SPIKE STUDIO — V0.3 locale

Depuis un terminal **normal** sur CachyOS :

```bash
cd "/home/pomercier/Disque_dur/Super_Spike_V_Ball"
./launch_editor.sh
```

Ouvrir ensuite **http://127.0.0.1:8766**. Ctrl+C arrête le serveur. Port alternatif :
`SPIKE_WEB_PORT=8767 ./launch_editor.sh`.

Le moteur utilise Python, Flask, Pillow et NumPy déjà détectés sur la machine. Aucun compte, aucun serveur distant, aucun téléchargement de ROM. La ROM source `rom/original.nes` est vérifiée automatiquement; le bouton Vérifier une ROM compare simplement le SHA-256 d'une autre copie dans le navigateur. Ouvrir index.html seul ne suffit pas, car les conversions utilisent le moteur local.

## Workflow

1. Équipes : noms des duos, adversaires, affiliations et abréviations.
2. Terrains : sélectionner une ressource, éditer le nom et les couleurs déverrouillées. Télécharger le template transparent (512×240) ou la planche 128×128.
3. Carte et illustrations : carte commune des deux sélections, quatre portraits, sept illustrations. Template transparent 256×240. Les dimensions de la zone illustrée sont affichées par le formulaire de région.
4. Image : sélectionner PNG/JPEG/WebP, mode Image → tuiles et nametable, choisir la région (multiples de 8), importer. Pour une photo détaillée, simplifier par 2, 4 ou 8, réduire la région ou créer un pixel art original. Le mode Tile Swap accepte une planche 128×128 ou un overlay dont les occurrences répétées restent compatibles.
5. Prévisualiser/valider : l'API compile réellement le projet et renvoie le fond reconstruit. Masque, grille, caméra des terrains et repères des États. Les marqueurs sont des guides à l'écran; le vrai curseur NES reste un sprite original.
6. Dessin: peindre une tuile 8×8 ou la gommer dans l'éditeur de ressources. Pour le dessin pixel par pixel, ouvrir CHR expert, choisir la banque et la tuile, choisir l'indice 0–3 et dessiner; importer une planche 64×64 ou l'exporter. Le mode expert peut modifier toute tuile CHR y compris celles partagées, d'où l'avertissement explicite.
7. Enregistrer le projet JSON (modifications et images utilisateur), ouvrir un projet ultérieurement, annuler/rétablir ou restaurer. Compiler/exporter télécharge la ROM générée et/ou IPS et le rapport diff. Le serveur ne modifie jamais le fichier original ou les configurations principales.

## Exemples

- Ouvrir le projet synthétique `build/phase3_combined/project.json` : carte abstraite, portrait et illustration géométriques, nouveaux noms expérimentaux. Les images sont des gabarits originaux de test, non des choix artistiques définitifs.
- `build/phase3_all_groups/` : les douze groupes remplacés par des motifs originaux simples.
- `build/screenshots/phase3_comparison.png` : preuves FCEUX locales.

## Limites et statut

Le moteur impose budgets de tuiles et RLE exacts, sans agrandir la ROM ni déplacer le code. Les images trop complexes sont refusées; simplifier ne garantit pas toute image arbitraire. Les palettes et layouts non vérifiés sont protégés en mode sûr. 8 192 tuiles sont éditables en expert, mais les positions des éléments graphiques des menus/titres/HUD non cartographiés ne disposent pas encore toutes d'un éditeur de composition visuel. Les coordonnées des États ne sont pas réassignées; seul le graphisme de carte change. Les tests effectués ne constituent pas une certification sur console NES réelle.

API Flask testée en mémoire (6 tests, dont projet combiné, image importée, aperçu, export IPS, blocage d'origine et CHR expert). JavaScript vérifié par `node --check web_editor/app.js`. Le sandbox d'exécution de l'agent interdit la création d'un socket local : l'ouverture effective de la page dans un navigateur n'a pas été testée dans cet environnement. Le lanceur doit être exécuté dans le terminal utilisateur normal.


## Import d’un panorama complet (nouveau)

Dans **Terrains**, sélectionner le décor, puis **Panorama complet · optimisation NES**.
Déposer une image de la scène complète, et non seulement du ciel. Le moteur convertit la scène
en 392 × 240 sans la recadrer sur la seule bande supérieure. Le cadre noir est détecté
automatiquement ; les quatre marges sont ajustables en pourcentage. Le mode pixel art
utilise un échantillonnage net ; le mode photo reprend un filtrage LANCZOS.

Le moteur recherche les couleurs NES permises, optimise les attributs 16 × 16,
construit un dictionnaire de tuiles exclusives 8 × 8, puis ajuste l'encodage RLE
par programmation dynamique si le placement naïf dépasse le budget. Il préserve
les longueurs de flux, les tuiles et cellules protégées, la ROM source et le code.
La vidéo et le son ne sont pas modifiés. Les flux physiques qui se chevauchent
(US Navy) sont verrouillés. Le mode classique est conservé.

Le bouton **Optimiser / prévisualiser / valider** affiche la source alignée, le
rendu réellement reconstruit depuis la ROM, la carte d'erreur et les RMSE de 0 à 255
(zone éditable et scène entière, avant/après). Ce n'est pas un pourcentage de
fidélité visuelle. À Los Angeles, **Accorder le boîtier du pointage** permet de
recolorer le boîtier statique et deux bandes latérales, sans toucher aux chiffres.
Le public animé peut être réécrit par le jeu (75 cellules observées sur LA).
Cocher **Conserver les tuiles réécrites pendant le match** pour un résultat plus stable,
au prix de moins de liberté graphique. Les tribunes latérales, le filet, le
terrain et les données dynamiques du HUD restent protégés.

**Tester le match dans FCEUX** compile le projet, lance une instance locale avec
une séquence déterministe, et retourne trois captures réellement émises par
l'émulateur et le score. Le terrain est sélectionné via le hook de test RAM
déjà prouvé, sauf Exercise. Aucune modification du score ni du code exécutable.
FCEUX doit être installé. Le serveur et le test sont locaux uniquement.

Validation : `OPENBLAS_NUM_THREADS=1 python tests/validate_panorama.py` crée une
maquette originale et une ROM de preuve dans `build/panorama/`. Il accepte
également un chemin d'image locale en argument. Ne pas confondre cette maquette
avec le fichier de référence de l'utilisateur. Les 54 tests exécutés comprennent
neuf imports complexes, contrôle des pixels hors masque, déterminisme, validation
des options et test FCEUX par l'API. Voir `build/panorama/README.md`.

### Haute fidélité — Los Angeles

Ce mode optionnel isole deux banques de fond dans les banques CHR 122/123,
initialement vides, via le descripteur de terrain confirmé par les traces MMC3.
Il autorise les panneaux du boîtier (48 cellules), les extrémités des bandeaux
et les couleurs décoratives supplémentaires. Le moteur synchronise également
les deux tables de restauration propres à ce terrain (tuiles et attributs)
utilisées après le panneau POINT. Les tables partagées et le code du jeu
restent inchangés. Les motifs du public réécrits en jeu sont adaptés dans
les banques privées et les autres motifs peuvent être détaillés.

Réglages de la démonstration : Panorama complet, Haute fidélité, palette
Jardin, rééchantillonnage Mixte, logos, couleurs et détail du public activés.
Le résultat est une adaptation NES, non une reproduction pixel à pixel.
Le pointage garde son animation d'origine (y compris les écrans noirs transitoires).
Projet et ROM : `build/reference_fix/validated/`. Le mode classique demeure
disponible sur les neuf terrains.

## Remplacement automatique du décor — qualité maximale

Le réglage **Placement de l’image** propose deux cadrages. **Vue complète**
convertit la composition entière vers 392 × 240 et applique les zones
remplaçables du terrain. **Paysage au-dessus des gradins** recadre une image
indépendante dans une bande de 392 × 72, avec les zones statiques autorisées
comme masque. Le public, le filet, le sol et le tableau de pointage restent
dans leur configuration d’origine avec ce second placement.

La **Priorité de conversion** permet de donner plus de poids aux détails de la
bande supérieure. Les variantes de palette de Los Angeles peuvent réunir le
vert clair et le vert sombre dans un même bloc d’attributs et affecter le ciel,
le blanc et la brique à une autre palette. Les modes existants de projet
restent chargeables. Si les attributs optimisés ne tiennent pas dans leur
budget RLE, le moteur reprend les attributs d’origine et recalcule les tuiles.
L’éditeur signale ce repli.

Le dépôt d'une image PNG/JPEG/WebP dans le mode Panorama lance par défaut une
recherche bornée de conversions réelles. Le bouton **Remplacer le décor · qualité
maximale** relance cette recherche avec les marges choisies. Décocher
**Optimiser automatiquement après import** pour régler manuellement les paramètres.

Le moteur compare les variantes à une même cible 392 × 240, en tenant compte des
couleurs, des contours et de la perte de teintes locales, plutôt que de la seule
erreur RGB globale. Après compression RLE, il affine les motifs CHR selon leurs
placements réels, puis compare une ou deux passes de réallocation. La recherche
conserve les modes sans raffinement et écarte les conversions illégales. Un profil
de public persistant est exigé pour la sélection automatique ; Los Angeles utilise
ses banques privées validées et les autres terrains conservent les motifs
réécrits par le jeu. Les flux, masques, et palettes restent contrôlés.

Les paramètres gagnants sont inscrits dans le projet JSON, exportable puis
réimportable. L'aperçu reconstruit la ROM entière et détecte les conflits avec
les autres éditions en cours. Le bouton FCEUX est indépendant et doit être
utilisé avant de partager un nouveau décor. Le score comparatif n'est pas un
pourcentage de ressemblance. Une photographie ou un art détaillé reste limité
par la palette 2C02, les quadrants 16 × 16, les tuiles 8 × 8 et les données
réécrites en cours de match. Les décors de match et l'interface sont distincts.
