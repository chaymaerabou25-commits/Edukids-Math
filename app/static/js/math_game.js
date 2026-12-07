/* Page /jeu/maths : questions, réponse au micro ou au pavé numérique, score.
 *
 * L'URL dit quoi jouer : ?game=eclair (10 questions), ?game=marchand (5) ou
 * ?lesson=<leçon> (5). Le joueur vient de la session : aucun identifiant n'est envoyé.
 *
 * Le navigateur ne connaît jamais la bonne réponse : il envoie ce que l'enfant a dit à
 * /api/game/math/answer, et le serveur répond correct / incorrect / unclear / revealed.
 * Pas de chronomètre.
 */
(function () {
  "use strict";

  const GAMES = {
    eclair: { title: "⚡ Calcul éclair", rounds: 10 },
    marchand: { title: "🛒 Le marchand", rounds: 5 },
  };
  // Mêmes titres que les cartes du tableau de bord (templates/dashboard.html).
  const LESSONS = {
    "addition-20": "Additions jusqu'à 20",
    "soustraction-20": "Soustractions jusqu'à 20",
    "addition-soustraction-100": "Additions et soustractions jusqu'à 100",
    "monnaie-euros": "Compter avec des euros",
    tables: "Les tables de multiplication",
    "addition-retenue": "Additions avec retenue",
    "monnaie-rendre": "Rendre la monnaie",
    "multiplication-2-chiffres": "Multiplications à 2 chiffres",
    division: "Divisions",
    fractions: "La moitié, le quart…",
    "monnaie-centimes": "Monnaie avec centimes",
  };
  const LESSON_ROUNDS = 5;

  const FETCH_TIMEOUT_MS = 8000;
  const PAUSE_MS = 1500; // temps de lire le message avant la question suivante
  const LOGIN = "/login";

  const $ = (id) => document.getElementById(id);
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  const views = { intro: $("math-intro"), play: $("math-play"), end: $("math-end") };
  const display = $("math-display");
  const keys = $("math-keys");

  /** Ce que l'URL demande : { title, rounds, query } ou null si elle ne veut rien dire. */
  function readChoice() {
    const params = new URLSearchParams(window.location.search);
    const game = params.get("game");
    const lesson = params.get("lesson");
    if (game !== null && lesson === null && Object.hasOwn(GAMES, game)) {
      return { ...GAMES[game], query: new URLSearchParams({ game }) };
    }
    if (lesson !== null && game === null && Object.hasOwn(LESSONS, lesson)) {
      return {
        title: `📘 ${LESSONS[lesson]}`,
        rounds: LESSON_ROUNDS,
        query: new URLSearchParams({ lesson }),
      };
    }
    return null;
  }

  const choice = readChoice();
  let game = null; // { total, index, score, question, busy }
  let session = 0; // change à chaque partie : ignore les réponses d'une partie finie

  function showView(name) {
    for (const [key, view] of Object.entries(views)) view.hidden = key !== name;
  }

  function setBusy(busy) {
    if (game) game.busy = busy;
    for (const key of keys.querySelectorAll("button")) key.disabled = busy;
  }

  /** Erreur qui arrête le jeu (mauvaise adresse, leçon d'une autre classe). */
  function stop(message) {
    session += 1;
    game = null;
    voice.stop();
    $("math-start").hidden = true;
    $("math-rules").textContent = "";
    $("math-error").textContent = message;
    showView("intro");
    $("math-title").focus();
  }

  // --- Voix : KikoVoice gère le micro, ses états et ses erreurs ---------------------------
  const voice = KikoVoice.create({
    button: $("math-mic"),
    bubble: $("math-kiko"),
    status: $("math-mic-status"),
    endpoint: "/api/game/math/answer",
    unsupportedMessage: "Ici, je ne peux pas t'écouter. Tape ta réponse avec les touches !",
    buildPayload: (text) =>
      game && game.question && !game.busy
        ? { question_id: game.question.question_id, text }
        : null,
    onReply,
  });

  // --- Déroulement -----------------------------------------------------------------------
  function start() {
    session += 1;
    game = { total: choice.rounds, index: 0, score: 0, question: null, busy: false };
    showView("play");
    nextQuestion();
  }

  async function nextQuestion() {
    const mine = session;
    if (game.index >= game.total) {
      finish();
      return;
    }
    setBusy(true);
    game.question = null;
    display.value = "";
    $("math-hint").textContent = "";
    $("math-retry").hidden = true;

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
    let response = null;
    let body = null;
    try {
      response = await fetch(`/api/game/math/question?${choice.query}`, {
        signal: controller.signal,
        headers: { Accept: "application/json" },
      });
      body = await response.json();
    } catch {
      /* pas de réseau, délai dépassé ou corps illisible : traité juste en dessous */
    } finally {
      clearTimeout(timer);
    }
    if (mine !== session) return;

    if (response && response.status === 401) {
      window.location.assign(LOGIN); // session finie
      return;
    }
    if (response && response.status === 400) {
      stop((body && body.error) || KikoApi.MESSAGES.unknown); // leçon d'une autre classe
      return;
    }
    if (!response || !response.ok || !body) {
      $("math-kiko").textContent = "🤖 Oups, je n'arrive pas à préparer la question. Réessaie !";
      $("math-retry").hidden = false;
      $("math-retry").focus();
      return;
    }

    game.index += 1;
    game.question = body;
    const money = body.unit === "cents";
    $("math-progress").textContent = `Question ${game.index}/${game.total}`;
    // Espaces insécables : « 50 € » et « rend-il ? » ne sont jamais coupés en fin de ligne.
    $("math-question").textContent = body.prompt.replace(/ ([€?])/g, " $1");
    $("math-question").classList.toggle("long", body.prompt.length > 30);
    $("math-kiko").textContent = voice.supported
      ? "À toi ! Dis ta réponse ou tape-la."
      : "À toi ! Tape ta réponse avec les touches.";
    $("math-euro").hidden = !money;
    $("math-comma").hidden = !money;
    setBusy(false);
    $("math-question").focus();
    voice.speak(body.spoken);
  }

  /** Réponse du serveur à ce que l'enfant a dit ou tapé. */
  async function onReply(data) {
    const mine = session;
    if (!game) return;
    display.value = "";

    if (data.status === "unclear") {
      voice.say(data.message, data.emoji);
      return;
    }
    if (data.status === "incorrect") {
      $("math-hint").textContent = data.hint ? `💡 ${data.hint}` : "";
      voice.say([data.message, data.hint].filter(Boolean).join(" "), data.emoji);
      $("math-kiko").textContent = `${data.emoji} ${data.message}`;
      return;
    }

    // correct ou revealed : la question est terminée
    if (data.status === "correct") game.score += 1;
    $("math-hint").textContent = "";
    setBusy(true);
    await Promise.all([voice.say(data.message, data.emoji), sleep(PAUSE_MS)]);
    if (mine === session) nextQuestion();
  }

  function finish() {
    const { score, total } = game;
    game.question = null;
    showView("end");
    const stars = score === total ? "🏆" : score >= total / 2 ? "⭐" : "🌱";
    const message =
      score === total
        ? "Incroyable ! Tu as tout trouvé !"
        : score >= total / 2
          ? "Bravo ! Tu as bien travaillé !"
          : "Bien essayé ! Chaque partie te rend plus fort.";
    $("math-score").textContent = `${stars} ${score} sur ${total}`;
    $("math-end-message").textContent = message;
    $("math-end-title").focus();
    voice.speak(`${message} Tu as trouvé ${score} réponse${score > 1 ? "s" : ""} sur ${total}.`);
  }

  // --- Pavé numérique ----------------------------------------------------------------------
  function press(key) {
    if (!game || game.busy || !game.question) return;
    if (key === "ok") {
      if (display.value) voice.ask(display.value);
    } else if (key === "back") {
      display.value = display.value.slice(0, -1);
    } else if (key === ",") {
      if (game.question.unit === "cents" && display.value && !display.value.includes(",")) {
        display.value += ",";
      }
    } else if (display.value.length < 7) {
      display.value += key;
    }
  }

  keys.addEventListener("click", (event) => {
    const key = event.target.closest("button[data-key]");
    if (key) press(key.dataset.key);
  });
  // Clavier physique : chiffres, virgule, Retour arrière, Entrée.
  document.addEventListener("keydown", (event) => {
    if (views.play.hidden || event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.target.closest("button, a")) {
      if (event.key === "Enter" || event.key === " ") return; // active le bouton ou le lien
    }
    if (/^\d$/.test(event.key)) press(event.key);
    else if (event.key === "," || event.key === ".") press(",");
    else if (event.key === "Backspace") press("back");
    else if (event.key === "Enter") press("ok");
    else return;
    event.preventDefault();
  });

  $("math-retry").addEventListener("click", nextQuestion);
  $("math-replay").addEventListener("click", start);
  $("math-start").addEventListener("click", start);
  // Quitter la page coupe le micro et la voix.
  window.addEventListener("pagehide", () => voice.stop());

  // --- Démarrage ---------------------------------------------------------------------------
  if (!choice) {
    stop("Je ne connais pas ce jeu. Retourne au tableau de bord et choisis-en un !");
  } else {
    $("math-title").textContent = choice.title;
    document.title = `${choice.title.replace(/^\S+\s/, "")} – Kiko l'explorateur`;
    $("math-rules").textContent =
      `${choice.rounds} questions. Dis ta réponse au micro, ou tape-la avec les touches. ` +
      "Prends ton temps !";
    $("math-start").hidden = false;
    $("math-start").focus();
  }
})();
