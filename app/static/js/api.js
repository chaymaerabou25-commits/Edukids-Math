/* Appels à notre API, avec des messages d'erreur lisibles par un enfant.
 *
 *   const result = await KikoApi.send("POST", "/api/auth/login", { nickname, pin });
 *   result.ok      -> true si le serveur a répondu 2xx
 *   result.status  -> code HTTP (0 si le serveur n'a pas répondu)
 *   result.data    -> corps JSON, ou null
 *   result.error   -> phrase à afficher quand ok est false
 *
 * send() ne lève jamais d'exception.
 */
(function () {
  "use strict";

  const AVATARS = { robot: "🤖", fox: "🦊", cat: "🐱", owl: "🦉", panda: "🐼", dino: "🦖" };

  const MESSAGES = {
    network: "Oups, Kiko n'arrive pas à se connecter. Vérifie la connexion et réessaie !",
    busy: "Trop d'essais ! Attends une minute, puis réessaie.",
    unknown: "Oups, ça n'a pas marché. Réessaie dans un instant !",
  };

  // Pour ces codes, le serveur écrit déjà sa phrase pour un enfant (app/routes/auth.py).
  // Pour les autres (404, 500…), son texte est technique : on affiche le nôtre.
  const CHILD_FRIENDLY = [400, 401, 403, 409];

  function childMessage(status, data) {
    if (status === 0) return MESSAGES.network;
    if (status === 429) return MESSAGES.busy;
    const text = data && typeof data.error === "string" ? data.error.trim() : "";
    return CHILD_FRIENDLY.includes(status) && text ? text : MESSAGES.unknown;
  }

  async function send(method, url, body) {
    const options = { method, headers: { Accept: "application/json" } };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }

    let response;
    try {
      response = await fetch(url, options);
    } catch {
      return { ok: false, status: 0, data: null, error: MESSAGES.network };
    }

    let data = null;
    try {
      data = await response.json();
    } catch {
      /* 204 ou corps non JSON */
    }
    return {
      ok: response.ok,
      status: response.status,
      data,
      error: response.ok ? "" : childMessage(response.status, data),
    };
  }

  /** Ne garde que 4 chiffres dans un champ « code secret ». */
  function digitsOnly(input) {
    input.addEventListener("input", () => {
      const clean = input.value.replace(/\D/g, "").slice(0, 4);
      if (clean !== input.value) input.value = clean;
    });
  }

  window.KikoApi = { AVATARS, MESSAGES, send, digitsOnly, isPin: (v) => /^[0-9]{4}$/.test(v) };
})();
