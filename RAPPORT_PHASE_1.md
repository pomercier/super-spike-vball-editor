# Rapport de checkpoint — Phases 0 et 1

**Gate 0 : PASS. Gate 1 : PASS pour les inventaires, l'édition et les preuves applicables; arrêt utilisateur obligatoire avant la phase 2.**

## Gate 0 — Audit

- Source : 262 160 octets, iNES, MMC3 mapper 4, PRG 128 Kio, CHR 128 Kio, mirroring horizontal, pas de trainer.
- SHA-256 avant/après reconstruction : `48f3ebb95f2436b9ba9f50ab4fe9d3509409f38727a56e6e4f376ce2f03849f9`. Diff = 0.
- `rom/original.nes` est en lecture seule. `original.nes` à la racine n'a été ni déplacé ni modifié.
- 128 banques CHR de 1 Kio, 32 planches de 4 Kio; export/import 2bpp exact pour chacune.
- FCEUX 2.8.1, Python 3.14.10, Pillow. Xvfb indisponible en pratique (Qt/xcb); contournement offscreen avec driver SDL dummy.
- 8 captures canoniques dans `build/screenshots/phase0/`, trace `workspace/traces/phase0_ppu.csv`, état `workspace/savestates/phase0_patched.fc2` non vide.

## Gate 1 — Duos jouables

| Duo | Limite prudente (nom / partenaire) | Fenêtres PRG RLE (début → fin exclusive) |
|---|---|---|
| GEORGE / MURPHY | 6 / 6 | 0x71E9→0x71F4 / 0x71F4→0x7206 |
| AL / JOHN | 2 / 4 | 0x73B9→0x73C0 / 0x73C0→0x73D0 |
| BILLY / JIMMY | 5 / 5 | 0x753C→0x7547 / 0x7547→0x7559 |
| ED / MICHAEL | 2 / 7 | 0x76D4→0x76DB / 0x76DB→0x76EE |

Menu CHARACTER SELECT : deux cycles complets, entre autres. Encodage font 0x60–0x79 et espace FF, RLE simple confirmé par comparaison exacte à la VRAM. Portraits CHR non modifiés.

## Adversaires

| Mode | Stage | Affiliation | Abréviation résultat | Lieu / remarque |
|---|---:|---|---|---|
| American Circuit | 0 | FLORIDA | FL | DAYTONA |
| American Circuit | 1 | NEW HAMPSHIRE | NH | NEW YORK |
| American Circuit | 2 | ILLINOIS | IL | CHICAGO |
| American Circuit | 3 | TEXAS | TX | LAS VEGAS |
| American Circuit | 4 | HAWAII | HI | LOS ANGELES |
| World Cup | 5 | JAPAN | JPN | Hawaii |
| World Cup | 6 | ITALY | ITA | Hawaii |
| World Cup | 7 | AUSTRALIA | AUS | Hawaii |
| World Cup | 8 | MEXICO | MEX | Hawaii |
| World Cup | 9 | BRAZIL | BRA | Hawaii |
| Special Match | 10 | US NAVY | USN | spécial |
| Special Match | 11 | USSR | USR | spécial |
| Exercise | 12 | NEW YORK | NY | affiliation en RAM, pas d'intro nommée |

Source exacte du mapping : table PRG 0x15901 (adresse CPU $9901 dans banque 10); la RAM $54 indexe le stage et la RAM $80 contient l'affiliation adverse. Sondes FCEUX au PC $97C4 avant lecture de la table; les 12 stages ont été capturés avec des affiliations correctes. L'exercice a été atteint naturellement via le menu. Les cinq villes du circuit sont distinctes du nom des équipes et seront éditées au Gate 2.

Les sept noms mondiaux utilisent un lettrage graphique en deux lignes de tuiles CHR, indexées dans un flux PRG RLE. Les fenêtres sont prouvées par dumps VRAM. Glyphes disponibles : A B C E I J L M N O P R S T U V X Y Z et espace. Largeurs de JAPAN, ITALY, AUSTRALIA, MEXICO, BRAZIL, US NAVY, USSR : respectivement 10, 9, 17, 11, 11, 14, 8 colonnes de tuiles de 8 pixels. La réencodabilité à taille exacte est contrôlée à chaque build.

## Affiliations et résultats

- 50 noms américains, 50 vérifiés à l'écran (49 au cycle 1P, OREGON affiché comme affiliation 2P par défaut). Table 0x1D630, 50 records de 15 octets : 14 caractères + FF. Alphabet C0–D9, espace 48.
- 57 abréviations résultat (50 États + 7 adversaires internationaux), table PRG 0x1DD59, records de 3 octets. La routine CPU E145 lit la table à DD59,Y; l'adresse d'affiliation est issue de $7F ou $80. Affichage sprites OAM, vérifié avec CA TEAM, QC TEAM et ESP TEAM.
- Les HUD en match affichent les scores numériques. Les fins du circuit américain et du circuit mondial ont été atteintes en fixture de test stage/score RAM puis jeu effectif : écrans CONGRATULATIONS et générique mondial, sans nom individuel supplémentaire.
- Aucun duo caché distinct confirmé. US NAVY et USSR sont des matchs spéciaux explicitement présents dans les données; ils ne sont pas des sélections supplémentaires du menu des personnages.
- Les illustrations et inscriptions décoratives (ex. U.S.S.R. sur la banderole du terrain) sont des ressources distinctes, à traiter au Gate 2.

## Validation

Configuration temporaire : GEORGE → PIERRE, MURPHY → MARC, JAPAN → SPAIN, JPN → ESP, CALIFORNIA → QUEBEC, CA → QC.
- 59 octets modifiés dans les seules fenêtres PRG de données déclarées; 0 octet CHR/en-tête/exécutable modifié.
- 2 matchs comparés avant/après, captures à l'entrée et 300 trames ensuite : 4 comparaisons identiques pixel par pixel.
- 11 tests automatisés réussis (dont vérification des 16 entrées éditables, 50 affiliations, rejet de débordement, rejet de glyphes invalides, rejet des métadonnées modifiées, OAM résultat et réapplication du patch).
- `build/phase1_demo/diff_report.json` et `build/phase1_demo/patch.ips` (127 octets) ; build de référence sans modification dans `build/patched.nes`.
- Les PNG comparatifs sont `build/screenshots/phase1_reference.png` et `build/screenshots/phase1_demo_comparison.png`.

## Limites et checkpoint

Les tournois n'ont pas été joués intégralement depuis leur tout premier match : les écrans avancés et de fin sont obtenus via des fixtures RAM de test, puis la séquence de jeu et le résultat réels. Les tailles des noms sont des limites conservatrices; les glyphes manquants et la géométrie des labels mondiaux n'ont pas été refaits. Aucun visuel d'origine n'a été remplacé.

**Prochaine action : indiquer les nouveaux noms des duos, des affiliations adverses et leurs abréviations.** Conformément à AGENT_PROMPT.md, la phase 2 n'est pas entamée avant ce checkpoint. Les noms temporaires de la démo ne sont pas appliqués au build principal.

## Reproduction complète

`python3 tests/reproduce_phase1.py` a été exécuté avec succès : 27 lancements FCEUX, 11 tests réussis, reconstruction et patch IPS vérifiés. Journal : `build/reproduction_phase1.log`.
