/* Page /dashboard : en-tête du joueur, accueil de Kiko, filtre des leçons, compte. */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const LOGIN = "/login";
  const GRADE_NAMES = { "cp-ce1": "CP-CE1", "ce2-cm1": "CE2-CM1", cm2: "CM2" };

  const pageError = $("page-error");
  const bubble = $("kiko");

  function goToLogin() {
    window.location.assign(LOGIN);
  }

  // --- Joueur connecté --------------------------------------------------------------------
  function showPlayer(player) {
    $("player-avatar").textContent = KikoApi.AVATARS[player.avatar] || "🙂";
    $("player-nickname").textContent = player.nickname; // textContent : jamais de HTML

    // Leçons : seules celles du niveau du joueur restent affichées.
    for (const card of document.querySelectorAll("#lessons [data-lesson]")) {
      card.hidden = card.dataset.grade !== player.grade;
    }
    $("lessons-grade").textContent = GRADE_NAMES[player.grade] || "";

    // Message d'accueil local : aucun appel à l'IA tant que l'enfant ne parle pas à Kiko.
    const voice = KikoVoice.create({
      button: $("mic-btn"),
      bubble,
      status: $("mic-status"),
      textForm: $("talk-form"),
      textInput: $("talk-input"),
    });
    const how = voice.supported
      ? "Appuie sur le micro pour me parler !"
      : "Écris-moi ton message juste en dessous !";
    bubble.textContent = `🤖 Salut ${player.nickname} ! Je suis Kiko. ${how}`;

    $("loading").hidden = true;
    $("dashboard").hidden = false;
    return voice;
  }

  async function start() {
    const result = await KikoApi.send("GET", "/api/auth/me");
    if (result.status === 401) return goToLogin(); // session finie entre-temps
    if (!result.ok) {
      $("loading").hidden = true;
      pageError.textContent = result.error;
      return;
    }
    const voice = showPlayer(result.data);
    wireAccount(voice);
  }

  // --- Déconnexion et effacement du compte ------------------------------------------------
  function wireAccount(voice) {
    const logoutBtn = $("logout-btn");
    logoutBtn.addEventListener("click", async () => {
      logoutBtn.disabled = true;
      voice.stop();
      const result = await KikoApi.send("POST", "/api/auth/logout");
      if (result.ok) return goToLogin();
      logoutBtn.disabled = false;
      pageError.textContent = result.error;
    });

    const dialog = $("erase-dialog");
    const eraseBtn = $("erase-btn");
    const form = $("erase-form");
    const pin = $("erase-pin");
    const error = $("erase-error");
    const confirm = $("erase-confirm");
    KikoApi.digitsOnly(pin);

    eraseBtn.addEventListener("click", () => {
      voice.stop();
      form.reset();
      error.textContent = "";
      dialog.showModal();
      pin.focus(); // le focus va au champ, pas au premier bouton
    });
    $("erase-cancel").addEventListener("click", () => dialog.close());
    // Fermeture (bouton ou Échap) : le code ne reste pas dans le champ, le focus revient.
    dialog.addEventListener("close", () => {
      form.reset();
      eraseBtn.focus();
    });
    pin.addEventListener("input", () => {
      error.textContent = "";
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!KikoApi.isPin(pin.value)) {
        error.textContent = "Ton code secret a 4 chiffres.";
        pin.focus();
        return;
      }
      confirm.disabled = true;
      const result = await KikoApi.send("DELETE", "/api/auth/me", { pin: pin.value });
      if (result.ok || result.status === 401) return goToLogin(); // 401 : déjà déconnecté
      confirm.disabled = false;
      error.textContent = result.error;
      pin.value = "";
      pin.focus();
    });
  }

  start();
})();
