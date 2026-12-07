# Kiko l'explorateur

Jeu éducatif vocal de maths pour enfants de primaire, avec un agent IA, Kiko. Backend Flask, Gemini, MySQL.

## Démarrage

Il faut Python 3.11 ou plus, Git, et Docker Desktop pour MySQL (facultatif, voir plus bas).

### Windows (PowerShell)

```powershell
git clone https://github.com/Sosodu13/kiko.git
cd kiko
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"   # valeur à coller dans SECRET_KEY
docker compose up -d
flask --app wsgi db upgrade
flask --app wsgi run --debug
```

Sous Windows, la commande est `py` tant que l'environnement n'est pas activé (`python` seul ouvre parfois le Microsoft Store). Une fois `(.venv)` affiché au début de la ligne, `python` fonctionne.

### macOS / Linux

```bash
git clone https://github.com/Sosodu13/kiko.git
cd kiko
python3 -m venv .venv && . .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"   # valeur à coller dans SECRET_KEY
docker compose up -d
flask --app wsgi db upgrade
flask --app wsgi run --debug
```

### Le fichier `.env`

`.env` n'est jamais partagé par Git : chaque PC a le sien. À remplir avant `docker compose up -d` :

- `SECRET_KEY` : la valeur générée ci-dessus (obligatoire).
- `MYSQL_PASSWORD` et `MYSQL_ROOT_PASSWORD` : deux mots de passe au choix. Le mot de passe de `MYSQL_PASSWORD` doit être recopié dans `DATABASE_URL`, à la place de `change-me`.
- `GEMINI_API_KEY` : facultatif.
- `MYSQL_PORT` : si `docker compose up -d` répond « ports are not available … 3306 », un autre MySQL occupe déjà ce port. Mettre `MYSQL_PORT=3307` et remplacer `3306` par `3307` dans `DATABASE_URL`, puis relancer `docker compose up -d`.

Sans Docker : supprimer la ligne `DATABASE_URL` de `.env` et sauter `docker compose up -d`. L'application crée alors un fichier SQLite local (`flask --app wsgi db upgrade` reste nécessaire).

Chaque PC a sa propre base : les comptes créés sur un PC n'existent pas sur un autre.

Ouvrir http://127.0.0.1:5000.

Les fois suivantes : activer l'environnement, `git pull`, `python -m pip install -r requirements.txt`, `docker compose up -d`, `flask --app wsgi db upgrade`, puis `flask --app wsgi run --debug`.

`SECRET_KEY` est obligatoire (l'application refuse de démarrer sans) : `python -c "import secrets; print(secrets.token_hex(32))"`.

Sans `GEMINI_API_KEY`, Kiko répond avec des messages préécrits (`"source": "fallback"`). Sans `DATABASE_URL`, l'application utilise un fichier SQLite local.

La clé Gemini se crée dans Google AI Studio.

## API

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/health` | État du service et de la configuration Gemini |
| POST | `/api/auth/register` | Créer un compte et ouvrir la session : `{"nickname", "pin", "avatar", "grade"}` |
| POST | `/api/auth/login` | Se connecter : `{"nickname", "pin"}` |
| POST | `/api/auth/logout` | Se déconnecter |
| GET | `/api/auth/me` | Le joueur connecté |
| DELETE | `/api/auth/me` | Effacer le joueur et toutes ses données : `{"pin"}` |
| POST | `/api/tutor/hello` | Kiko salue le joueur connecté |
| POST | `/api/tutor/talk` | Le joueur parle à Kiko : `{"text"}` |
| GET | `/api/game/math/question?game=` ou `?lesson=` | Nouvelle question : jeu `eclair` ou `marchand`, ou une leçon du niveau du joueur. Renvoie `question_id`, `prompt`, `spoken`, `unit` — jamais la réponse ni les indices |
| POST | `/api/game/math/answer` | Répondre : `{"question_id", "text"}` → `correct`, `incorrect` (indice), `unclear` ou `revealed` (3e erreur, seule réponse qui contient la solution) |

Toutes les routes sauf `/api/health`, `register`, `login` et `logout` demandent une session (401 sinon). Le joueur vient du cookie de session, jamais d'un identifiant envoyé par le navigateur.

Valeurs autorisées : `pin` = exactement 4 chiffres ; `avatar` parmi `robot, fox, cat, owl, panda, dino` ; `grade` parmi `cp-ce1, ce2-cm1, cm2`.

## Tests

```bash
python -m pytest -q
```

Les tests utilisent SQLite en mémoire et un Gemini simulé : aucune clé ni réseau nécessaires.

## Structure

```
app/
  __init__.py          create_app()
  extensions.py        db, migrate, limiter
  auth.py              session : current_player(), login_required
  models.py            Player, Progress, Attempt, Badge, GameQuestion
  routes/              system, pages (/login, /dashboard, /jeu/maths), auth, tutor, game
  games/               math_generators (questions), feedback (messages locaux)
  services/            llm_service (Gemini + repli), content_filter, answer_parser
  static/, templates/  interface
config.py              Config, TestConfig
migrations/            historique du schéma
tests/
```

Voir `CLAUDE.md` pour les règles du projet et l'avancement.
