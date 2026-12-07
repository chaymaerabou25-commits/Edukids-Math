/* Voix de Kiko : micro (reconnaissance vocale) -> /api/tutor/talk -> synthèse vocale.
 *
 * Sans framework, réutilisable par les jeux :
 *   const voice = KikoVoice.create({ button, bubble, status, textForm, textInput });
 *   voice.say("Combien font 3 + 4 ?");   // Kiko parle
 *   voice.ask("sept");                   // envoie un texte à Kiko et lit sa réponse
 *   voice.stop();                        // coupe l'écoute et la voix
 *
 * Options pour les jeux (le chat fonctionne sans elles) :
 *   endpoint            adresse du POST (défaut : /api/tutor/talk)
 *   buildPayload(text)  corps JSON à envoyer (défaut : { text }) ; null = ne rien envoyer
 *                       Le joueur vient de la session : aucun identifiant n'est envoyé.
 *   onReply(data)       reçoit la réponse JSON à la place du « Kiko lit reply.message »
 *   unsupportedMessage  texte affiché quand le navigateur n'a pas de reconnaissance vocale
 * say() renvoie une promesse tenue quand Kiko a fini de parler ; speak() lit sans toucher à la bulle.
 *
 * Aucun son n'est enregistré ni stocké ici : seul le texte reconnu part vers notre serveur.
 * Le micro ne s'active qu'au clic sur le bouton.
 */
(function () {
  "use strict";

  const FETCH_TIMEOUT_MS = 8000;

  const LABELS = {
    ready: "Appuie pour parler",
    listening: "J'écoute…",
    thinking: "Kiko réfléchit…",
    speaking: "Kiko parle",
  };

  const MESSAGES = {
    timeout: "Kiko a besoin d'un peu plus de temps. Réessaie dans un instant !",
    network: "Oups, Kiko n'arrive pas à répondre. Vérifie la connexion et réessaie !",
    denied: "Je n'ai pas le droit d'écouter. Demande à un adulte d'autoriser le micro.",
    silence: "Je n'ai rien entendu. Appuie et parle bien fort !",
    noMic: "Je ne trouve pas de micro. Demande de l'aide à un adulte.",
    unsupported: "Ici, je ne peux pas t'écouter. Écris-moi ton message !",
  };

  function create(options) {
    const { button, bubble, status, textForm, textInput } = options;
    const endpoint = options.endpoint || "/api/tutor/talk";

    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    const synth = window.speechSynthesis || null;

    let state = "ready";
    let recognition = null;
    let frenchVoice = null;
    let speechId = 0;

    function setState(next) {
      state = next;
      button.dataset.state = next;
      button.disabled = next === "thinking";
      button.setAttribute("aria-label", LABELS[next]);
      if (status) status.textContent = LABELS[next];
    }

    // --- Synthèse vocale -------------------------------------------------------------
    function pickVoice() {
      const voices = synth.getVoices();
      frenchVoice =
        voices.find((v) => v.lang === "fr-FR") ||
        voices.find((v) => v.lang && v.lang.toLowerCase().startsWith("fr")) ||
        null;
    }

    if (synth) {
      pickVoice(); // souvent vide au chargement : la liste arrive avec voiceschanged
      synth.addEventListener("voiceschanged", pickVoice);
    }

    /** Lit `text` à voix haute. La promesse est tenue quand Kiko a fini (ou a été coupé). */
    function speak(text) {
      return new Promise((resolve) => {
        if (!synth) {
          setState("ready");
          resolve();
          return;
        }
        synth.cancel();
        const id = ++speechId;
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.lang = "fr-FR";
        if (frenchVoice) utterance.voice = frenchVoice;
        const done = () => {
          // Une phrase coupée par la suivante ne doit pas éteindre l'état « Kiko parle ».
          if (id === speechId && state === "speaking") setState("ready");
          resolve();
        };
        utterance.onend = done;
        utterance.onerror = done;
        setState("speaking");
        synth.speak(utterance);
      });
    }

    /** Affiche `text` dans la bulle et le lit à voix haute. */
    function say(text, emoji) {
      bubble.textContent = emoji ? `${emoji} ${text}` : text;
      return speak(text);
    }

    // --- Appel au serveur ------------------------------------------------------------
    function defaultPayload(text) {
      return { text };
    }

    async function ask(text) {
      const clean = String(text || "").trim();
      if (!clean) {
        say(MESSAGES.silence, "👂");
        return;
      }
      const body = (options.buildPayload || defaultPayload)(clean);
      if (!body) {
        setState("ready");
        return;
      }
      setState("thinking");

      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
      let reply;
      try {
        const response = await fetch(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
          signal: controller.signal,
        });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        reply = await response.json();
      } catch (error) {
        const aborted = error && error.name === "AbortError";
        say(aborted ? MESSAGES.timeout : MESSAGES.network, aborted ? "⏳" : "🤖");
        return;
      } finally {
        clearTimeout(timer);
      }

      if (options.onReply) {
        options.onReply(reply); // le jeu décide quoi dire (souvent avec say)
        if (state === "thinking") setState("ready");
      } else {
        say(reply.message, reply.emoji);
      }
    }

    // --- Reconnaissance vocale -------------------------------------------------------
    function listen() {
      let heard = false;
      let failed = false;

      recognition = new Recognition();
      recognition.lang = "fr-FR";
      recognition.continuous = false; // un seul résultat final, puis arrêt automatique
      recognition.interimResults = false;
      recognition.maxAlternatives = 1;

      recognition.onresult = (event) => {
        const result = event.results[event.results.length - 1];
        if (!result.isFinal) return;
        heard = true;
        current.stop();
        ask(result[0].transcript);
      };

      recognition.onerror = (event) => {
        if (event.error === "aborted") return; // arrêt demandé par nous
        failed = true;
        if (event.error === "not-allowed" || event.error === "service-not-allowed") {
          say(MESSAGES.denied, "🔒");
        } else if (event.error === "no-speech") {
          say(MESSAGES.silence, "👂");
        } else if (event.error === "audio-capture") {
          say(MESSAGES.noMic, "🎤");
        } else {
          say(MESSAGES.network, "🤖"); // "network" : Chrome transcrit en ligne
        }
      };

      const current = recognition;
      recognition.onend = () => {
        if (recognition === current) recognition = null;
        if (!heard && !failed && state === "listening") say(MESSAGES.silence, "👂");
      };

      setState("listening");
      try {
        recognition.start();
      } catch {
        recognition = null;
        setState("ready");
      }
    }

    function stop() {
      if (recognition) recognition.abort();
      if (synth) synth.cancel();
      setState("ready");
    }

    // --- Branchements ----------------------------------------------------------------
    function showTextForm() {
      if (textForm) textForm.hidden = false;
    }

    button.addEventListener("click", () => {
      if (state === "listening" || state === "speaking") {
        stop();
      } else if (state === "ready") {
        if (synth) synth.cancel();
        listen();
      }
    });

    if (textForm && textInput) {
      textForm.addEventListener("submit", (event) => {
        event.preventDefault();
        const text = textInput.value;
        textInput.value = "";
        if (state !== "thinking") ask(text);
      });
    }

    setState("ready");
    if (!Recognition) {
      // Navigateur sans reconnaissance vocale : le champ texte remplace le micro.
      button.hidden = true;
      if (status) status.hidden = true;
      showTextForm();
      bubble.textContent = `✏️ ${options.unsupportedMessage || MESSAGES.unsupported}`;
    }

    return { say, speak, ask, stop, supported: Boolean(Recognition) };
  }

  window.KikoVoice = { create };
})();
