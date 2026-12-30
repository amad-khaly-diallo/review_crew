# review-crew

[English](README.md) · Français

Une équipe d'agents Claude relit un projet Python en lecture seule et rend un rapport classé par gravité.

C'est un projet d'apprentissage construit avec le Claude Agent SDK pour Python. Ce n'est pas un produit. Les choix, les échecs et les coûts sont racontés dans [docs/lessons.md](docs/lessons.md) (en anglais).

![Une relecture du projet billing](docs/demo.gif)

## Le problème

Un seul agent à qui l'on demande de tout relire mélange les sujets. Il commence par la sécurité, dérive vers le style, oublie les tests. Chaque fichier lu reste dans son contexte, qui se remplit vite. À la fin, il a moins de place pour raisonner sur ce qu'il a trouvé.

Un agent généraliste a aussi souvent accès à un shell. Il peut alors lancer n'importe quelle commande dans le projet relu, y compris une commande qui modifie ou supprime des fichiers.

## La solution

Le travail est découpé entre un lead et trois sous-agents. Chaque sous-agent a un seul sujet, ses propres outils et son propre contexte. Le lead ne reçoit que leurs conclusions.

Le lead (`LEAD_PROMPT` dans `sub_agents.py`) ne relit pas le code lui-même. Il appelle les trois sous-agents, attend leurs rapports, fusionne les findings, retire les doublons et rend un rapport structuré. Le résumé et les champs `problem` et `fix` sont rédigés en français.

Les trois sous-agents sont définis dans le dictionnaire `AGENTS` :

| Sous-agent | Ce qu'il cherche | Outils |
|---|---|---|
| `security_reviewer` | secrets codés en dur, injection SQL, authentification ou JWT fragiles, routes sans contrôle d'accès | `Read`, `Grep`, `Glob`, `scan_secrets` |
| `test_reviewer` | lance la suite de tests, puis cherche les routes et fonctions publiques sans test | `Read`, `Grep`, `Glob`, `run_tests` |
| `quality_reviewer` | code dupliqué, fonctions trop longues, noms flous, erreurs non gérées, code mort, conditions de bord | `Read`, `Grep`, `Glob` |

Tous les agents utilisent le modèle `haiku` pour garder un coût bas.

Deux outils maison sont exposés par un serveur MCP en processus, nommé `review` (`make_review_server` dans `tools.py`) :

- `scan_secrets` parcourt les fichiers `.py` du projet (hors `.venv`) avec une expression régulière et liste les affectations suspectes de `password`, `secret`, `api_key` ou `token` à une chaîne littérale.
- `run_tests` lance `pytest` avec le Python du `.venv` du projet relu et renvoie le code de sortie et les 40 dernières lignes de la sortie.

Le rapport suit le modèle Pydantic `Report` de `report.py` : un `summary` et une liste de `Finding` avec `severity` (`critical`, `high`, `medium`, `low`), `category` (`security`, `tests`, `quality`), `file`, `line`, `problem`, `fix`, `evidence` (les lignes de code qui montrent le problème, copiées telles quelles) et `confidence` (`high`, `medium`, `low`).

### Le vérificateur

Après l'équipe, un agent vérificateur (`VERIFIER_PROMPT`, `verify.py`) relit le code de chaque finding, en lecture seule. Il rejette ceux dont la preuve n'existe pas, que le code contredit, ou qui ne sont qu'une préférence de style. C'est le code Python qui retire les findings rejetés, pas le lead. En cas de doute, le vérificateur garde le finding. S'il ne rend pas de réponse utilisable, le rapport est gardé tel quel. Il a son propre budget, égal à `budget_usd` : une relecture complète peut donc coûter jusqu'au double de ce plafond. `--no-verify` ou `verify = false` le désactive.

## La boucle

```mermaid
flowchart TD
    CMD["uv run review-crew dossier"] --> LEAD["Lead (LEAD_PROMPT)"]

    LEAD -->|Agent| SEC[security_reviewer]
    LEAD -->|Agent| TST[test_reviewer]
    LEAD -->|Agent| QUA[quality_reviewer]

    SEC --> SCAN["MCP scan_secrets"]
    TST --> CAN{"can_use_tool<br/>ask_before_running"}
    CAN -->|"l'humain répond y"| RUN["MCP run_tests"]
    CAN -->|refus| TST

    SEC --> PRE
    TST --> PRE
    QUA --> PRE
    PRE{"Hook PreToolUse<br/>block_sensitive_reads<br/>(Read, Grep, Glob)"} -->|autorisé| FILES["Fichiers du dossier relu"]
    PRE -->|refusé| DENY["Lecture bloquée"]

    SCAN --> POST
    RUN --> POST
    FILES --> POST
    POST["Hook PostToolUse<br/>log_tool_use"] --> AUDIT[("audit.jsonl")]

    SEC -->|conclusions| LEAD
    TST -->|conclusions| LEAD
    QUA -->|conclusions| LEAD

    LEAD --> REPORT["Rapport structuré (Report)<br/>reports/report-AAAAMMJJ-HHMMSS.json"]
    REPORT --> QA["Questions de suivi<br/>(ClaudeSDKClient)"]
```

## Les garde-fous

Lecture seule. Les options du lead (`team_options` dans `options.py`) interdisent `Bash`, `Write`, `Edit` et `NotebookEdit`. Les outils autorisés sont `Read`, `Grep`, `Glob`, `Agent` et `mcp__review__scan_secrets`. Le dossier relu sert de répertoire de travail (`cwd`). Les réglages Claude de l'utilisateur et ceux du projet relu sont ignorés (`setting_sources=[]`) : les seconds pourraient lancer des hooks.

Hook de blocage des lectures sensibles. `make_block_sensitive_reads` dans `hooks.py` construit un hook `PreToolUse` branché sur `Read|Grep|Glob`. Il résout le chemin demandé, puis refuse tout chemin situé hors du dossier relu et tout chemin dont un élément commence par `.env` ou `.venv`. Le hook ne voit que le chemin demandé, donc des règles `Read(...)` dans `disallowed_tools` cachent aussi ces fichiers aux recherches lancées sur tout le dossier.

Journal d'audit. Le hook `PostToolUse` `log_tool_use` ajoute une ligne JSON dans `audit.jsonl`, à la racine de ce dépôt, après chaque appel d'outil. La ligne contient l'heure, l'agent (`lead` par défaut), le nom de l'outil, ses arguments et la taille de la réponse. Le contenu de la réponse n'est pas enregistré. Le fichier est ignoré par git.

Validation humaine avant `run_tests`. `run_tests` ne figure pas dans les outils autorisés, donc chaque appel passe par le callback `can_use_tool`, ici `ask_before_running` dans `permissions.py`. Il pose la question dans le terminal. Il faut taper `y` pour accepter. Toute autre réponse refuse. Le callback laisse passer `StructuredOutput`, qui sert à rendre le rapport, et refuse tout autre outil non prévu.

Plafonds. Le lead est limité à `max_turns=10` et `max_budget_usd=0.60`. Le `security_reviewer` a en plus `maxTurns=8`. `run_tests` coupe `pytest` après 30 secondes. Il lance `pytest` avec un environnement réduit : `PATH` plus deux variables de test fixes, sans le reste de vos variables d'environnement.

## Lancer le projet

Il faut Python 3.13 ou plus et [uv](https://docs.astral.sh/uv/).

```bash
uv sync
export ANTHROPIC_API_KEY=...
```

La cible peut être n'importe quel projet Python qui a un `.venv` à sa racine avec `pytest` installé, et une suite de tests.

```bash
uv run review-crew chemin/vers/le/projet
```

Pendant la relecture, le terminal demande l'accord avant de lancer les tests. À la fin, le résumé s'affiche, puis les findings triés du plus grave au moins grave. Le rapport complet est enregistré dans `reports/report-AAAAMMJJ-HHMMSS.json`. L'identifiant de session est écrit dans `reports/last-session.txt`.

Après le rapport, la même session `ClaudeSDKClient` reste ouverte. Vous pouvez poser des questions de suivi sur le rapport. Une ligne vide termine la session.

Pour rouvrir une session plus tard sans relancer de relecture :

```bash
uv run review-crew chemin/vers/le/projet --resume "$(cat reports/last-session.txt)"
```

Avec `--resume`, le programme passe directement aux questions de suivi.

## Relire une branche

```bash
uv run review-crew chemin/vers/le/projet --diff main
```

Avec `--diff`, les agents ne relisent que les changements faits depuis `main`, y compris ceux qui ne sont pas encore commités. Les fichiers jamais ajoutés à git ne sont pas vus. Les findings sur des fichiers non modifiés sont retirés. Sans changement, aucun appel payant n'est fait.

| Option | Effet |
|---|---|
| `--ci` | ne pose aucune question et s'arrête après le rapport |
| `--fail-on high` | avec `--ci`, gravité à partir de laquelle le code de sortie est 1 (`high` par défaut) |
| `--allow-tests` | lance les tests sans demander. Sans elle, `--ci` ne les lance pas |
| `--markdown fichier.md` | écrit aussi le rapport sous forme de commentaire GitHub |
| `--no-verify` | saute le vérificateur |

Le code de sortie est 2 quand il n'y a pas de rapport ou quand une option, un fichier ou une branche est invalide.

### Configuration du projet relu

Un fichier `.review-crew.toml` à la racine du projet relu peut changer ces réglages, tous facultatifs :

```toml
budget_usd = 0.60
test_timeout_s = 30
ignore = ["migrations"]        # jamais lu par les agents
verify = true                  # vérificateur après l'équipe


[models]
quality_reviewer = "sonnet"    # aussi : lead, security_reviewer, test_reviewer, verifier

[test_env]
DATABASE_URL = "sqlite:///./test.db"
```

Avec `--diff`, ce fichier est lu dans la branche de base. Une pull request ne peut donc pas s'en servir pour cacher ses propres fichiers.

### Sur GitHub

`action.yml` relit une pull request et publie un commentaire, mis à jour à chaque push :

```yaml
on: pull_request

permissions:
  contents: read
  pull-requests: write

# Un nouveau push annule la relecture en cours
concurrency:
  group: review-crew-${{ github.event.pull_request.number }}
  cancel-in-progress: true

jobs:
  review:
    # Les pull requests venant d'un fork n'ont pas accès à la clé
    if: github.event.pull_request.head.repo.full_name == github.repository
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
        with:
          fetch-depth: 0
          persist-credentials: false
      # Épinglée sur un commit relu, pas sur une branche : la clé API passe par cette action
      - uses: amad-khaly-diallo/review_crew@<sha-du-commit>
        with:
          anthropic-api-key: ${{ secrets.ANTHROPIC_API_KEY }}
```

Chaque push déclenche une relecture payante. N'ajoutez `allow-tests: "true"` que si vous faites confiance à toutes les personnes qui peuvent pousser du code : les tests tournent dans le même job que la clé API, et du code malveillant pourrait la lire.

L'action a tourné sur une vraie pull request d'un autre projet (0,01 $ pour deux fichiers de configuration). Ce premier essai a montré un défaut : le chef d'équipe avait lancé ses sous-agents en arrière-plan et rendu un rapport vide sans les attendre, avec une vérification verte. Un hook refuse maintenant les sous-agents en arrière-plan.

## Tests

```bash
uv run pytest
uv run ruff check
```

Ces tests couvrent les hooks, les permissions, les outils, le mode `--diff`, la ligne de commande et le calcul du score. Ils n'appellent pas l'API. GitHub Actions les lance à chaque pull request et à chaque push sur `main`.

## Évaluation

Pour mesurer la qualité des relectures, des bugs ont été plantés dans un projet de test. Ce projet vit dans `sandbox/`, qui n'est pas versionné. Les 5 bugs attendus sont décrits dans `evals/expected.json` : deux en sécurité (une injection SQL, un mot de passe codé en dur), un en tests (une route sans test), deux en qualité (une erreur de condition de bord, une exception avalée).

`evals/score.py` lit un rapport et compte un bug comme trouvé si un finding vérifie trois conditions : son chemin de fichier se termine par celui attendu, sa catégorie est la bonne, et son texte (`problem` et `fix`) contient au moins un des mots-clés listés. Dans `evals/cases/`, un finding rangé dans une autre catégorie compte aussi si son champ `problem` correspond à l'expression régulière `elsewhere` du bug, plus stricte.

```bash
uv run python evals/score.py reports/report-AAAAMMJJ-HHMMSS.json
```

Score du dernier rapport (`reports/report-20261215-162347.json`) : **4/5**. Le bug manqué est l'erreur de condition de bord, mais il n'était pas encore planté au moment de ce rapport : les 4 bugs réellement présents ont donc tous été trouvés.

Depuis, ce bug a été planté dans `sandbox/data.py`, et des imports manquants qui empêchaient la suite de tests du sandbox de démarrer ont été corrigés. Aucune relecture n'a encore été mesurée sur cette nouvelle version.

Ce chiffre est à prendre avec prudence :

- 5 bugs, c'est très peu. Un bug de plus ou de moins change le score de 20 points.
- La correspondance par mots-clés est fragile. Un finding juste mais formulé autrement compte comme manqué. Un finding vague qui contient le bon mot compte comme trouvé.
- Les prompts ont été ajustés en regardant ces mêmes bugs. Le prompt du `quality_reviewer` mentionne par exemple les conditions de bord. Le score risque donc de surestimer ce que l'équipe trouverait sur un autre projet.
- Une seule exécution ne dit rien de la variance d'une relecture à l'autre.

### Mesurer sur plusieurs projets

`evals/cases/` contient trois petits projets versionnés, avec 18 bugs plantés :

| Projet | Rôle | Bugs |
|---|---|---|
| `reservation` | réglage des prompts (version étendue de `sandbox/`) | 8 |
| `billing` | contrôle : ne jamais régler les prompts en le regardant | 10 |
| `inventory` | sans bug planté, pour compter les fausses alertes | 0 |

Chaque bug de sécurité ou de qualité a une preuve dans `proofs/` : un test qui ne passe que si le bug est présent. Pour les bugs de la catégorie `tests`, un contrôle vérifie que la fonction n'apparaît dans aucun test.

```bash
uv run python evals/run.py --check      # vérifie les cas et les preuves, gratuit
uv run python evals/run.py              # affiche les relectures prévues et leur coût maximal, gratuit
uv run python evals/run.py --yes        # lance les relectures, payant
uv run python evals/run.py --summary    # affiche le tableau des résultats, gratuit
```

Quatre configurations se comparent avec `--configs` : `team` (l'équipe actuelle), `solo` (un seul agent, avec les mêmes consignes et le même budget), `team-sonnet-quality` (`sonnet` pour le `quality_reviewer`) et `team-verified` (l'équipe suivie du vérificateur). Pour `team-verified`, le rapport d'avant le vérificateur est gardé et affiché comme `team-verified (avant)` : les deux lignes comparent les mêmes relectures. Une relecture déjà enregistrée dans `evals/results/` n'est pas relancée. Il faut donc vider ce dossier après un changement de prompt.

Un finding hors liste n'est pas forcément faux : il peut signaler un vrai défaut non planté. Le chiffre le plus proche d'un taux de fausses alertes est celui d'`inventory`.

Premiers résultats, avec une seule relecture par projet :

| Projet | Bugs trouvés | Mal classés | Findings hors liste | Coût | Durée |
|---|---|---|---|---|---|
| `billing` (contrôle) | 10/10 | 3 | 8 | 0,01 $ | 37 s |
| `reservation` (réglage) | 8/8 | 0 | 16 | 0,02 $ | 47 s |
| `inventory` (sans bug planté) | - | - | 10 | 0,01 $ | 24 s |

Ces chiffres sont provisoires :

- Une seule relecture par projet ne dit rien de la variance.
- Les bugs sont petits, classiques et plantés exprès. Un vrai projet est plus difficile.
- La règle de score a été corrigée après lecture de ces rapports. La première version donnait 7/10 à `billing`, car trois bugs bien décrits étaient rangés dans une autre catégorie. Ils comptent maintenant comme trouvés, mais « mal classés ».
- Le bruit est élevé : sur `inventory`, un des 10 findings signale un vrai défaut que je n'avais pas vu (une quantité de 2,5 est acceptée), les autres sont mineurs.
- Le coût est celui annoncé par le SDK.

### Effet du vérificateur

Trois relectures par projet, chacune mesurée avant et après le vérificateur. Les prompts des agents demandaient déjà `evidence` et `confidence`. Le prompt du vérificateur n'a pas été modifié après les premiers résultats, et `billing` a été lancé en dernier.

| Projet | Bugs trouvés avant → après | Findings hors liste avant → après | Coût moyen avant → après | Durée moyenne avant → après |
|---|---|---|---|---|
| `billing` (contrôle) | 9,0/10 → 9,0/10 | 7,0 → 5,3 | 0,01 $ → 0,02 $ | 44 s → 62 s |
| `reservation` (réglage) | 7,7/8 → 7,7/8 | 17,3 → 15,0 | 0,02 $ → 0,03 $ | 66 s → 97 s |
| `inventory` (sans bug planté) | - | 8,3 → 4,0 | 0,01 $ → 0,01 $ | 32 s → 47 s |

- Aucun bug planté n'a été perdu : le vérificateur n'a rejeté aucun finding qui comptait.
- J'ai relu les 27 findings rejetés. Tous étaient du bruit : des préférences de style (longueur de ligne, nommage, petite duplication), des tests manquants qui existaient, et des affirmations fausses, par exemple « ce message est construit à trois endroits » alors qu'il n'apparaît qu'à deux. Deux ou trois rejets se discutent, comme un cas limite non testé de `low_stock`.
- Le vrai défaut d'`inventory` (une quantité de 2,5 acceptée) a été gardé à chaque fois.
- Le vérificateur n'est pas constant : un même finding peut être gardé dans une relecture et rejeté dans une autre.
- Il retire surtout du bruit de faible gravité. Il ne trie pas les findings plausibles mais discutables, qui restent nombreux sur `reservation`.
- Les bugs manqués (`sql-injection` 1 fois sur 3, `hardcoded-signing-key` 2 fois sur 3, `shared-default-list` 1 fois sur 3) l'étaient déjà par l'équipe, avant le vérificateur. Les anciens chiffres de `team`, mesurés sur une seule relecture avec les anciens prompts, ne permettent pas de dire si demander une preuve a changé le rappel.
- Coût du vérificateur : moins d'un centime par relecture.

## Limites connues

- `run_tests` suppose `.venv/bin/python` dans le dossier relu, donc un chemin de type Linux ou macOS. Sans ce `.venv`, l'outil renvoie une erreur.
- `run_tests` fixe par défaut `JWT_SECRET_KEY` et `DATABASE_URL` pour les besoins du projet de test. Un autre projet peut les changer dans `[test_env]`.
- `scan_secrets` ne lit que les fichiers `.py` et ne reconnaît que des affectations simples.
- Avec un budget de 0,60 dollar et 10 tours, une relecture d'un gros projet peut s'arrêter avant le rapport. Le programme affiche alors `No structured report received`.
- `audit.jsonl` grossit à chaque exécution et n'est jamais purgé.
