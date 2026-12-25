# Gate 3 — Carte de sélection et éditeur Web local

**Gate 3 PASS dans FCEUX pour les ressources cartographiées. Version Web locale V0.3 implémentée, API validée; lancement de navigateur bloqué par la restriction socket du sandbox.**

## Audit

- Carte de sélection des États (1P/2P), cinq cartes d'introduction du circuit américain : fond CHR 28,29,30 partagé, banque 112 pour la police de sélection d'États et 31 pour le titre/labels américains. Fenêtre illustrée en tuiles x=3..28 et y=8..19 (208×96 px). Le moteur protège cadre, en-têtes, labels dynamiques et sprites OAM.
- La table de 50 coordonnées (Y,X) à l'offset PRG 0x1D41D a été prouvée par les 50 captures de curseurs visibles. Les clignotements masquent parfois OAM Y à 0xF0, sans changer la position. Les coordonnées et la couche OAM restent intacts; le tracé graphique de route du circuit peut être remplacé intentionnellement.
- Portraits 4 duos : zone 128×80, banques dédiées 52–59, décalage PPU de 8 px confirmé. Les sept illustrations de la Coupe du monde et des matchs spéciaux (banques 32–45) ont la même dimension de zone 128×80. Les titres et noms restent protégés.
- Les 17 contextes d'écran (6 carte, 4 portraits, 7 introductions) sont cartographiés dans 12 groupes. 17 426 écritures du chargeur RLE vérifiées; palette 16 octets, offsets exacts et indices modifiables, attributs 16×16, données chaînées, banques et zones.
- 1 505 slots CHR éditables associés aux groupes, dont 160 réservés dans les contextes observés; 941 slots des terrains au Gate 2. L'éditeur de banques permet d'accéder aux 8 192 tuiles physiques, avec avertissement expert des ressources partagées. 92/128 banques identifiées dans les traces, 1 496 correspondances complètes de banques. Usage dans les traces : `workspace/chr_usage.json`.

## Conversion et tests

Le moteur `tools/apply_map.py` prend en charge les images originales PNG 256×240, les planches 128×128, les palettes sûres et le remplacement par tuiles ou réagencement. Déduplication canonique, allouage de slots exclusifs, une palette par quadrant 16×16, encodage NES 2bpp et RLE de taille exacte. Le moteur a été renforcé par un encodeur RLE étendu (4 formes vérifiées), utilisé en repli lorsque les paquets courts ne suffisent pas. Aucune relocalisation. Les cellules protégées restent intactes après redécodage complet; si une modification de flux RLE contient un nom édité auparavant, la vérification porte sur l'écran décodé et non les seules positions binaires.

- Démo carte abstraite originale, portrait et illustration : 1 736 octets modifiés.
- Gabarits originaux pour chacun des 12 groupes, 5 688 octets : tous les 4 portraits et 7 illustrations ont été rendus dans FCEUX. La variante trop complexe du portrait Ed/Michael n'entrait pas dans les 151 octets RLE; un dessin simplifié a été accepté.
- Démo combinée, générée par API Web : équipes, lieu, carte, portrait, introduction ; 1 844 octets. Vérification IPS et démarrage réel FCEUX.
- 50 affiliations pour le joueur 1 + 50 pour le joueur 2, ROM originale et ROM démonstration, **200 confirmations et lancements effectifs du match**, vérification du vrai fond de match, de l'affiliation RAM et des deux curseurs OAM. Les screenshots hors fenêtre modifiée restent identiques; les 5 introductions américaines et leurs matchs sont également testés.
- Test de palette de carte : 1 octet autorisé, rendu modifié et pixels hors zone identiques.
- 13 tests Phase 3, 6 tests API Web, 15 tests Phase 2, 11 tests Phase 1 = 45 réussis. Tests de non-régression sur les captures, coordonnées, protection, SHA, recompilation et réapplication IPS. Source et build principal : 0 octet modifié.
- Les tests FCEUX ne constituent pas une certification physique sur NES. En expert les tuiles partagées peuvent volontairement altérer d'autres visuels; le code PRG n'est pas modifié par cette fonction.

## Éditeur Web

`web_editor/` : HTML/CSS/JavaScript original, serveur Python Flask sur localhost, moteur Python réutilisé, édition des noms, 9 terrains et 12 écrans, palettes, aperçu vrai build, import image et simplification, grille/caméra/masques, dessin de tuiles, édition CHR expert, export projet JSON/ROM/IPS/diff. Le serveur n'expose que les ressources locales autorisées, ne publie pas la ROM, refuse les origines externes et valide la source au SHA-256. Aucun fichier utilisateur n'est envoyé à un serveur distant.

Lancer `./launch_editor.sh` dans un terminal normal, puis http://127.0.0.1:8766. Le sandbox de l'agent refuse socket.socket (PermissionError), donc la page n'a pas pu être ouverte dans un vrai navigateur durant cette session; l'API en mémoire et la syntaxe JS ont été vérifiées. Ne pas publier le serveur ni les manifestes locaux contenant des octets originaux; une future version Pages nécessitera le portage du moteur et des manifestes publics minimaux.

## Fichiers

- `data/map_screen.json`, `workspace/map_layout.json` : écrans et contraintes.
- `assets/map/` : références locales, templates transparents, masques et planches.
- `tools/apply_map.py`, `tools/apply_chr.py`, `tools/inventory_maps.py`, `tools/inventory_chr_usage.py`.
- `tests/lua/test_map.lua`, `tests/test_phase3.py`, `tests/test_web_editor.py`.
- `build/screenshots/phase3_comparison.png`, `build/screenshots/phase3_all_groups.png`, `build/test_phase3_report.txt`, `build/test_web_editor_report.txt`.
- `build/phase3_combined/project.json` : projet démo à ouvrir dans l'éditeur.
- `launch_editor.sh`, `web_editor/README.md`.

La configuration principale reste identique au layout original. Phase 4/publication non entamée. Les graphiques peuvent être personnalisés via les ateliers; les compositions des autres menus non cartographiés restent à auditer si l'utilisateur souhaite en déplacer les éléments.
