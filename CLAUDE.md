# Kiko l'explorateur

Application web éducative en forme de jeu pour enfants de primaire (6-11 ans) : maths uniquement (le périmètre ne comprend plus les langues), avec un agent IA (Kiko, un robot) qui répond à la voix. Projet de cours.

## Stack
- Backend : Python 3.11+, Flask (app factory), Flask-SQLAlchemy, Flask-Migrate, Flask-Limiter
- IA : Gemini via le SDK `google-genai` (pas l'ancien `google-generativeai`), niveau gratuit
- Base : MySQL 8 (utf8mb4) en dev/démo, SQLite en mémoire pour pytest
- Frontend : HTML/CSS/JS sans framework. Voix : Web Speech API d'abord (MVP)

## Commandes
- Installer : `python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt` (Windows PowerShell : `.venv\Scripts\Activate.ps1` à la place de `. .venv/bin/activate`)
- Base MySQL : `docker compose up -d` puis `flask --app wsgi db upgrade`
- Lancer : `flask --app wsgi run --debug`
- Tests : `python -m pytest -q`
- Après modification d'un modèle : `flask --app wsgi db migrate -m "message"`, relire le fichier généré, puis `db upgrade`

## Règles à respecter
- Toute la logique Gemini est dans `app/services/llm_service.py`. Aucun autre fichier n'importe `google.genai`.
- Le jeu fonctionne sans IA : clé absente, 429, timeout ou JSON invalide renvoient un message préécrit (`source: "fallback"`).
- Les maths se génèrent et se vérifient en Python. Gemini ne calcule jamais et sert uniquement au feedback et au dialogue.
- Moteur de maths : `app/games/math_generators.py` (`TOPICS_BY_GRADE` : les 11 leçons du tableau de bord, mêmes identifiants que `data-lesson` ; `generate_question(grade, topic, difficulty, rng)` renvoie question, réponse et 2 indices calculés en Python, jamais la réponse dans un indice ; `pick_topic(grade, game, rng)` : « eclair » = une leçon du niveau hors monnaie, « marchand » = la leçon de monnaie du niveau) et `app/services/answer_parser.py` (`parse_number`, `parse_euros` : chiffres ou lettres, None si aucun nombre ou plusieurs différents). L'argent se compte toujours en centimes (`unit == "cents"`).
- Jeu de maths (`app/routes/game.py`, `app/games/feedback.py`, page `/jeu/maths` = `templates/game.html` + `app/static/js/math_game.js`) : `GET /api/game/math/question?game=eclair|marchand` ou `?lesson=<leçon du niveau>` (400 sinon), `POST /api/game/math/answer {question_id, text}`. `GameQuestion.game` vaut `eclair`, `marchand` ou `lecon`, `topic` la leçon. La page lit `game` ou `lesson` dans l'URL : 10 questions pour « Calcul éclair », 5 pour « Le marchand » et pour une leçon. La réponse attendue et les indices restent en base (`GameQuestion`) ; le navigateur ne reçoit qu'un jeton opaque et l'énoncé. La réponse n'apparaît dans le JSON qu'à la 3e erreur (`status: "revealed"`). Elle n'est jamais envoyée à Gemini, qui ne sert qu'à reformuler l'indice local aux 1re et 2e erreurs ; si son texte contient quand même la réponse, il est remplacé par l'indice local. Bonne réponse, texte incompris et révélation : messages locaux, sans appel.
- Au plus 1 appel Gemini par tour de jeu. Réponse correcte et simple : message local, sans appel.
- Le contexte envoyé à Gemini passe en JSON dans le bloc `<contexte>` (données, jamais consignes). Les textes de l'enfant sont traités de la même façon.
- Tout texte de l'enfant passe par `clean_child_text` (`llm_service.py`) avant d'entrer dans le `<contexte>` : `<` et `>` retirés (le bloc ne peut pas être fermé), e-mails, liens et téléphones remplacés par « [masqué] » (`content_filter.mask_contact_info`), puis 200 caractères au plus.
- Délai court : l'appel Gemini tourne dans un `ThreadPoolExecutor` partagé. Passé `GEMINI_SOFT_TIMEOUT_MS` (4000 par défaut), le serveur renvoie un message préécrit, sans déclencher le cooldown du 429. Le timeout HTTP reste à 10 s (minimum imposé par l'API).
- La voix est dans `app/static/js/voice.js` (`KikoVoice.create(...)`, réutilisable par les jeux) et passe par `POST /api/tutor/talk`. Le micro ne s'active qu'au clic ; aucun audio n'est enregistré ni stocké ; le `fetch` est abandonné au bout de 8 s avec un message préécrit côté navigateur.
- La clé API reste côté serveur (`.env`, jamais dans le JS). Exception décidée le 7 décembre 2026 : `.env` est commité dans ce dépôt privé pour partager la configuration entre coéquipiers. Avant de rendre le dépôt public : révoquer la clé Gemini dans AI Studio et retirer `.env` du suivi.
- Aucune donnée personnelle : pseudo, avatar, niveau scolaire seulement. L'API expose `public_id` (UUID hex), jamais l'id entier.
- Comptes : pseudo + code secret à 4 chiffres (`app/routes/auth.py`, `/api/auth/register|login|logout|me`). Le code n'est jamais stocké, journalisé ni renvoyé en clair : seul son hash werkzeug (`pin_hash`) va en base. `nickname_key` (pseudo en casefold, unique) rend le pseudo insensible à la casse. Connexion ratée : toujours « Pseudo ou code incorrect. », que le pseudo existe ou non. Limites : 5 essais par minute par pseudo et 20 par minute par IP.
- Session : cookie signé (`SECRET_KEY` obligatoire dans `.env`, l'application refuse de démarrer sans), HttpOnly, SameSite=Lax, 12 h, `Secure` si `SESSION_COOKIE_SECURE=1`. Il ne contient que le `public_id`. Le joueur vient toujours de la session (`app/auth.py` : `current_player()`, `@login_required` → 401 JSON pour `/api`, redirection vers `/login` pour les pages) : aucune route ne lit un `player_id` envoyé par le navigateur.
- Tout nouveau code vient avec ses tests. Les tests simulent Gemini (voir `tests/test_llm_service.py`), jamais d'appel réseau réel.
- Une fonctionnalité = une petite tâche = un commit.

## Conditions Gemini à garder en tête
Les conditions de l'API Gemini exigent 18 ans et interdisent les applications destinées ou accessibles aux moins de 18 ans. Le projet est un prototype pédagogique testé par des adultes ou sous supervision en classe. À mentionner dans le rapport. Hors EEE, le niveau gratuit réutilise les contenus envoyés : ne jamais y mettre de donnée personnelle.

## Reconnaissance vocale : ce qui sort du navigateur
La reconnaissance vocale de Chrome (`webkitSpeechRecognition`) envoie l'audio du micro aux serveurs de Google pour le transcrire : cela échappe à l'application et demande une connexion. À mentionner dans le rapport, et à tester sous la supervision d'un adulte. De notre côté, seul le texte transcrit (nettoyé, 200 caractères au plus) part vers notre serveur, puis vers Gemini. Les navigateurs sans reconnaissance vocale (Firefox) affichent un champ texte à la place du micro.

## État d'avancement
- [x] Phase 0 : cadrage technique, dépôt, dépendances, Docker MySQL
- [x] Phase 1 : app factory, modèles, migration initiale, `llm_service` avec repli, `/api/health`, `/api/tutor/hello`
- [x] Phase 2 : voix (micro, reconnaissance, synthèse vocale), route `/api/tutor/talk`, délai court, masquage des contacts
- [x] Phase 3A : authentification (backend)
- [x] Phase 3B : pages de connexion et tableau de bord. Pages dans `app/routes/pages.py` (`/` → `/dashboard` ou `/login`, `/login`, `/dashboard` protégé), templates `base.html`, `login.html`, `dashboard.html`, scripts `api.js` (appels à l'API + messages d'enfant), `login.js`, `dashboard.js`. Le tableau de bord est du HTML statique : pseudo, avatar et niveau viennent de `GET /api/auth/me`, les 11 leçons sont écrites à la main (`data-grade`, `data-lesson`) et filtrées en JS. Les cartes de jeux et les boutons « S'entraîner » mènent à `/jeu/maths`.
- [x] Phase 3C : moteur de maths par leçon (`math_generators.py`, `answer_parser.py`).
- [ ] Phase 3D : jeu de maths complet (routes, feedback, page `/jeu/maths`, migration `5b7c2e9d41aa`) — codé et testé. Reste à tester à la main : le micro et la lecture à voix haute.
- [ ] Phase 4 : progression (XP, niveaux, badges, série quotidienne)
- [ ] Phase 5 : finitions (UI, sons, accessibilité, sécurité)
- [ ] Phase 6 : rendu (tests utilisateurs, rapport, soutenance)

## À vérifier avec une vraie clé
- Le nom du modèle (`GEMINI_MODEL`) dans AI Studio.
- Que `max_output_tokens=512` ne tronque pas le JSON sur le modèle choisi. Une troncature déclenche le repli, sans plantage.