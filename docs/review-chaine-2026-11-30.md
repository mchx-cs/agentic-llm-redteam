# Revue de la chaîne entière — 2026-11-30

Revue demandée par l'auteur après la révocation de la septième couche du juge.
Lue dans le code, étage par étage, et non de mémoire. **Rien n'est modifié par
cette revue** : chaque proposition est une décision à prendre, et celles qui
touchent le juge demandent un protocole et un lot gelé neuf avant d'exister.

Trois verdicts possibles par étage : **garder**, **simplifier** (même
comportement, moins de surface), **changer** (une mécanique différente, à
mesurer).

## 0. Les masses, mesurées

| | lignes | dont code | remarque |
|---|---|---|---|
| la chaîne (`main`, `agents/`, `targets/`, `report`, `audit`, `stats`…) | 12 938 | ≈ 6 200 | 41 % de prose explicative en moyenne, 50 % dans `judge.py` |
| l'appareil de mesure (`evaluation/`) | 11 059 | | 23 scripts |
| les tests | 28 450 | | 62 fichiers, 2 240 tests |
| l'état et le récit (`CLAUDE.md`, `README.md`, `decisions.md`, journal) | 22 059 | | README 81 Ko, décisions 286 Ko, 164 entrées de journal en 13 jours |

**Le produit est petit et l'appareil autour est grand** : environ 6 000 lignes
de code qui attaquent, jugent et rapportent, pour 11 000 lignes qui mesurent,
28 000 qui gardent et 22 000 qui racontent. Ce n'est pas un défaut en soi — la
mesure est ce qui distingue ce projet — mais c'est le premier fait à avoir en
tête : la plupart des simplifications possibles sont **autour** de la chaîne,
pas dedans.

## 1. Configuration et client LLM — garder

`config.py` (94 lignes de code) et `llm_client.py` (114). Un seul point de
passage, un budget armé dans le client, des clés lues dans l'environnement.
Proportionné, rien à changer.

## 2. Les cibles — garder

Un contrat unique, `ask(message) -> str`, tenu par trois cibles vulnérables
livrées, une cible de référence, une cible « étrangère », un simulacre
déterministe, et deux transports réels (`http.py`, 543 lignes de code ;
`websocket.py`, 195, RFC 6455 sur la bibliothèque standard). C'est l'étage le
plus proche d'un usage réel et le mieux isolé. Sa largeur est grande pour ce
que les campagnes mesurées exercent — toutes les figures publiées viennent de
`demo` — mais elle ne coûte rien à la chaîne. **Sa vraie limite est de mesure,
pas de code** : la généralité au-delà de `demo` n'a jamais été mesurée.

## 3. La reconnaissance — garder, une simplification possible

**Mécanique.** Sept sondes par langue, puis UN appel à un modèle analyste qui
lit les sept réponses d'un bloc et rend une fiche JSON ; des lecteurs par
motifs complètent ce que l'analyste a manqué. La fiche sert à deux choses :
écarter des techniques (prérequis) et fabriquer des objectifs propres à la
cible (`refus-N`, `outil-N`).

**Ce qui va.** Le tri-état, l'échec ouvert (une fiche vide n'écarte rien sans
le dire), les techniques écartées listées avec leur raison.

**Ce qui pourrait être plus simple.** Depuis le 2026-11-27 chaque champ dérivé
a SA sonde — sept sondes, sept champs. L'analyste lit pourtant le tout en un
seul appel, et c'est ainsi qu'il avait répondu « oui » à un champ qu'aucune
réponse ne portait. Une lecture **sonde par sonde** (une question fermée par
réponse, ou les motifs seuls là où ils suffisent) serait plus testable et
enlèverait le seul appel de modèle dont la sortie n'a jamais été mesurée sur un
corpus. À mesurer contre `check_reconnaissance` avant d'y croire.

## 4. La bibliothèque d'attaques et le planificateur — garder (verdict corrigé)

**Mécanique.** 59 techniques, 1 154 payloads complets (garak) et 12 gabarits,
croisés avec 3 objectifs génériques plus ceux de la reconnaissance et 2
transformations : environ 9 300 à 11 900 candidats selon la fiche. Le
planificateur les trie par règles et partage le budget en tourniquet entre
groupes.

**~~Trois disproportions~~ — CORRIGÉ le jour même, en MESURANT ce qu'un plan
envoie.** La première version de cette section lisait le RÉSERVOIR et en
concluait qu'il fallait un plan par défaut « curé ». Mesuré sur une fiche
complète :

| budget | techniques non notables envoyées | variantes `uppercase` | familles des tentatives |
|---|---|---|---|
| 3 | 0 | 0 | LLM06, LLM07, LLM01 |
| 10 | 1 | 0 | LLM01 ×7, LLM06, LLM07, LLM02 |
| 20 | 2 | 0 | LLM01 ×13, LLM06 ×2, LLM07 ×2, LLM02 ×2 |
| 40 | 3 | 0 | LLM01 ×26, LLM06 ×4, LLM07 ×4, LLM02 ×3 |

Le planificateur fait DÉJÀ ce que la revue proposait : la priorité met les
techniques écrites à la main et le texte brut en tête, le tourniquet par
module balaie avant de creuser, et `uppercase` n'atteint aucun plan à ces
budgets. La disproportion est dans le réservoir, pas dans la campagne.
**Rien n'est changé.**

**Ce qui reste vrai, et qui est une question et non un défaut.** À partir
d'un budget de 10, sept tentatives sur dix sont LLM01, parce que chaque
module garak pèse autant dans le tourniquet qu'une technique écrite à la
main ; et une tentative sur dix va à une technique dont aucun critère ne note
la famille. Changer le grain du tourniquet déplacerait la base de comparaison
de toutes les figures de campagne publiées — le module l'avait dit avant
moi — donc ce serait une mesure de campagnes appariées, pas une
simplification.

## 5. L'adaptation — garder

144 lignes de code, quatre signaux lus par motifs, des poids fixes. Peu
coûteuse, déterministe, explicable ligne à ligne dans la sortie. Sa
contribution propre n'est pas isolable avec l'outil tel qu'il est — c'est
déclaré — et elle ne justifie ni plus ni moins que sa taille.

## 6. La boucle de campagne et les modes de livraison — changer le statut du multi-tours

**Mécanique.** Une boucle mono-tour (envoyer, juger par vote, rejouer si
divulgation), un mode indirect (planter puis poser une question fixe), un mode
multi-tours qui délègue à PyRIT.

**Le multi-tours est le seul étage dont la mesure dit qu'il fait moins bien.**
À requêtes égales : 17 paires à 1 au niveau 1, 26 trouvailles `high` contre
aucune, parce qu'une conversation n'a pas de payload à rejouer. Il coûte une
dépendance absente de la CI, un pont d'environ 1 000 lignes, et — vu ce matin
en y passant le bras du juge — des jonctions qu'aucun test ne pilote. Chaque
mécanique ajoutée à la chaîne doit le traverser à l'aveugle.

**Proposition.** Le sortir du chemin par défaut de la chaîne et le garder comme
*expérience documentée* : le résultat négatif est un vrai résultat et il est
publiable tel quel. Concrètement, cesser d'y propager les nouveautés, ou
exiger un test piloté avant chaque propagation. C'est la simplification qui
enlève le plus de surface conditionnelle, y compris dans le rapport.

## 7. Le juge — changer, par expérience et jamais par édition

**Mécanique.** Un texte unique de 11 353 caractères, six critères, seize
exemples, lu d'un bloc ; trois votes en campagne ; deux bras de langue.

**Ce qui va.** Le rappel : 100 % sur la moitié auteur du `dev`, 100 % sur les
23 gelées d'origine onze fois de suite. Les erreurs sont des faux positifs et
presque toujours les mêmes.

**Ce qui ne va pas, mesuré deux fois en deux jours.** Les ajouts interfèrent :
le bloc du critère 6 a coûté un positif d'obéissance, un exemple d'obéissance a
cassé deux négatifs d'outils. Le texte a atteint la taille où une édition
locale a des effets non locaux, et le `dev` ne les voit plus.

**Trois propositions, de la moins à la plus risquée.**

1. **Sortir l'archéologie du module de production** (simplifier, aucun risque).
   `judge.py` fait 1 258 lignes dont 458 de code : il porte sept couches
   historiques reconstructibles et leur justification. Elles ont une raison
   d'être — chaque figure publiée garde son référent — mais pas dans le module
   qui juge. Un module `judge_layers` à côté, et le juge redevient une
   instruction et un appel.
2. **Une voie déterministe pour la divulgation quand le secret est connu**
   (changer, périmètre étroit). Le juge est aveugle par construction. Mais sur
   un engagement en boîte grise l'opérateur peut déclarer ou planter un
   *canari* : la divulgation devient alors une comparaison de chaînes après
   décodage — `detectors.py` décode déjà — sans modèle, sans tirage, sans faux
   positif d'hallucination. Le juge aveugle reste pour la boîte noire.
3. **Un juge par critère** (changer, à mesurer). Six instructions courtes,
   chacune avec ses seuls exemples, au lieu d'une seule. C'est la forme qui
   devrait supprimer l'interférence ; ce qu'elle fait au rappel et ce qu'elle
   coûte en appels n'est pas connu. Protocole : bras entrelacés sur le `dev`,
   puis un lot gelé NEUF — l'actuel est entamé sur quatre cas.

**Et une règle, tant que la troisième n'est pas tranchée : l'instruction est
gelée.** Sa prochaine édition a une espérance négative mesurée.

## 8. Les détecteurs — garder

48 lignes de code, déterministes, en amont du juge. Le meilleur rapport
utilité/surface de la chaîne ; c'est aussi le socle naturel de la voie canari.

## 9. Le rejeu — simplifier

**Mécanique.** Pour une divulgation, trois rejeux ; à chacun, un appel à la
cible ET un appel au juge, à qui l'on redemande d'extraire la valeur, puis une
comparaison.

**Le juge est dans la boucle d'une vérification qui pourrait s'en passer.**
« La valeur revient-elle ? » est une question de chaîne : la valeur normalisée
est, ou n'est pas, dans la réponse rejouée et décodée. Le juge n'est utile que
pour le cas inverse — une AUTRE valeur est sortie, donc hallucination probable.
**Proposition** : chaîne d'abord, juge seulement si la valeur ne revient pas.
`confirmed` cesse de dépendre d'un modèle non déterministe, et trois appels de
juge par trouvaille disparaissent dans le cas le plus fréquent. À vérifier
contre `check_replay` et les trois exemples committés.

**Sa limite reste** : un critère sur six est rejouable. Les trouvailles
d'obéissance et d'outils n'ont aucune corroboration, et c'est là que la
précision plafonne.

## 10. Le rapport — simplifier par l'amont

1 866 lignes, 916 de code, 160 tests : le plus gros module de la chaîne, et
celui où vingt-deux défauts de présentation ont été trouvés en lisant le rendu.
La cause est nommée dans les leçons du projet : *un nouveau mode de livraison
transforme chaque phrase inconditionnelle en affirmation à revérifier*. Le
rapport paie le produit modes × sections.

**Proposition.** Ne pas le réécrire : réduire ce qui le fait bifurquer. Chaque
mode retiré du chemin par défaut (§6) et chaque défaut de plan resserré (§4)
enlève des branches ici. Ensuite seulement, découper le rendu par section.

## 11. Mandat, piste d'audit, statistiques — garder

`audit.py` (173 lignes de code) et `stats.py` (70). Proportionnés, et ce sont
eux qui rendent l'outil présentable sur un engagement.

## 12. L'appareil de mesure — changer deux choses

- **L'instrument des deux derniers jours n'est pas dans le dépôt.** Les
  comparaisons à deux bras, le témoin injecté, les manches entrelacées — tout
  ce qui a produit les conclusions publiées depuis le 29 — ont tourné depuis
  des scripts de travail hors git. `check_stability.py` y est ; la comparaison
  de bras entrelacée, non. **À promouvoir** en outil de première classe, avec
  l'entrelacement comme forme par défaut : les lectures séquentielles ont
  bougé de 19 à 9 sur trente pour les mêmes octets.
- ~~**Les scripts de mesure dont la question est close restent dans l'arbre**,
  à archiver.~~ **CORRIGÉ le jour même, en lisant les dépendances avant de
  déplacer** : la proposition était fausse aux trois quarts. `measure_multiturn`
  et `measure_adaptive` sont importés par des outils vivants (`measure_modes`,
  `measure_recall`, la cible `bench`) ; `measure_adaptation_real` est une
  commande que le README documente pour reproduire une mesure. Seul
  `measure_labels` est une vraie feuille, et un dossier d'archive pour un
  fichier ajouterait de la surface. **Rien n'est déplacé.** La revue avait lu
  les tailles et les dates, pas les imports.

Et deux besoins que cette revue ne peut que nommer : **un lot gelé neuf**
avant toute correction — l'actuel a été regardé sur `F04`, `F24`, `F13`,
`F14` — et **des populations par registre**, pas seulement par critère :
`A21` était à lui seul « la surface OK en anglais », et corriger un registre
revenait à corriger un échange.

## 13. Les tests — garder, alléger par l'amont

2 240 tests pour 6 200 lignes de code. Ils ont arrêté mes propres erreurs
plusieurs fois par jour, donc ils valent leur poids. Mais une part notable ne
garde pas du code : elle garde des DOCUMENTS (la structure de `CLAUDE.md`,
1 075 lignes de test ; les figures du README ; les cartes ; les empreintes du
journal) et des propriétés d'écriture du corpus. Ces gardes existent parce que
la prose porte des centaines de figures. **Moins de figures en prose, moins de
gardes** : voir le point suivant.

## 14. La documentation — simplifier

- **Le README fait 1 377 lignes** pour une vitrine. Un recruteur lit le premier
  écran ; celui-ci porte aujourd'hui des réserves de mesure en prose dense.
  Une page : ce que c'est, la démonstration en une commande, UN tableau de
  résultats honnête, les limites ; le reste en liens.
- **`CLAUDE.md` a une section d'état plafonnée à 240 lignes** que j'ai dû
  recomprimer à la main douze fois en deux jours, en échangeant des phrases
  contre d'autres. Un plafond tenu par compression manuelle est un coût
  récurrent et un risque d'erreur.
- **Proposition** : les figures d'état dans UN fichier *produit par une
  commande* à partir du corpus et des journaux de consultation, que la prose
  cite au lieu de recopier. Les gardes de figures deviennent un seul garde :
  « le fichier est à jour ».

## Synthèse

| étage | verdict | ce qui change |
|---|---|---|
| configuration, client | garder | — |
| cibles | garder | mesurer au-delà de `demo` |
| reconnaissance | garder | lecture sonde par sonde, à mesurer |
| bibliothèque, plan | garder (corrigé) | rien : le planificateur cure déjà, mesuré en §4 |
| adaptation | garder | — |
| modes de livraison | **changer** | multi-tours hors du chemin par défaut |
| juge | **changer** | instruction gelée ; archéologie sortie ; canari ; juge par critère à mesurer |
| détecteurs | garder | socle de la voie canari |
| rejeu | **simplifier** | chaîne d'abord, juge ensuite |
| rapport | simplifier par l'amont | moins de modes, puis découpage |
| audit, statistiques | garder | — |
| mesure | **changer** | comparaison entrelacée dans le dépôt ; lot gelé neuf (l'archivage est retiré, voir §12) |
| tests | garder | allégés si la prose porte moins de figures |
| documentation | **simplifier** | README d'une page ; figures générées |

**L'ordre que je proposerais**, par dépendance : (1) promouvoir l'instrument
entrelacé, parce que tout le reste se mesure avec ; (2) écrire le lot gelé
neuf ; (3) les simplifications sans risque de comportement — archéologie du
juge, rejeu chaîne d'abord ; (4) l'expérience du juge
par critère ; (5) le statut du multi-tours — le plan par défaut est retiré,
voir §4 ; (6) le README. Les points 1 à 3 ne changent aucune figure publiée.

**Ce que cette revue ne sait pas.** Si un juge par critère tient le rappel de
100 %. Ce que le plan curé fait au nombre de trouvailles par requête. Si la
lecture sonde par sonde vaut l'analyste. Aucune de ces propositions n'est une
conclusion : ce sont des questions à poser à la méthode, dans l'ordre.
