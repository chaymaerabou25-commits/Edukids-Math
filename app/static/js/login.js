/* Page /login : onglets « Je me connecte » / « Je crée mon compte » et leurs formulaires. */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const DASHBOARD = "/dashboard";

  // Mêmes règles que le serveur (app/routes/auth.py) : lettres, chiffres, espace, - ou _.
  const NICKNAME_RE = /^[\p{L}\p{N}_ \-]{2,20}$/u;

  const MESSAGES = {
    nickname: "Ton pseudo doit avoir entre 2 et 20 lettres ou chiffres, sans signes bizarres.",
    nicknameMissing: "Écris ton pseudo.",
    pin: "Ton code secret doit avoir exactement 4 chiffres.",
    pinDifferent: "Les deux codes ne sont pas pareils. Écris-les encore une fois !",
    avatar: "Choisis ton avatar !",
    grade: "Choisis ta classe !",
  };

  // --- Onglets (clavier : flèches, Début, Fin ; Tab passe au formulaire) ------------------
  const tabs = Array.from(document.querySelectorAll('[role="tab"]'));

  function selectTab(tab, moveFocus) {
    for (const other of tabs) {
      const selected = other === tab;
      other.setAttribute("aria-selected", String(selected));
      other.tabIndex = selected ? 0 : -1;
      $(other.getAttribute("aria-controls")).hidden = !selected;
    }
    if (moveFocus) tab.focus();
  }

  tabs.forEach((tab, index) => {
    tab.addEventListener("click", () => selectTab(tab, false));
    tab.addEventListener("keydown", (event) => {
      const last = tabs.length - 1;
      let target = null;
      if (event.key === "ArrowRight" || event.key === "ArrowDown") target = index === last ? 0 : index + 1;
      else if (event.key === "ArrowLeft" || event.key === "ArrowUp") target = index === 0 ? last : index - 1;
      else if (event.key === "Home") target = 0;
      else if (event.key === "End") target = last;
      if (target === null) return;
      event.preventDefault();
      selectTab(tabs[target], true);
    });
  });

  // --- Formulaires ----------------------------------------------------------------------
  for (const input of document.querySelectorAll("input.pin")) KikoApi.digitsOnly(input);

  /** Branche un formulaire : `check(values)` renvoie [message, champ à corriger] ou null. */
  function wire({ form, error, submit, url, check, body }) {
    // Le message disparaît dès que l'enfant corrige quelque chose.
    form.addEventListener("input", () => {
      error.textContent = "";
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const values = Object.fromEntries(new FormData(form));
      values.nickname = String(values.nickname || "").trim();

      const problem = check(values);
      if (problem) {
        error.textContent = problem[0];
        problem[1].focus();
        return;
      }

      error.textContent = "";
      submit.disabled = true;
      const result = await KikoApi.send("POST", url, body(values));
      if (result.ok) {
        window.location.assign(DASHBOARD);
        return; // le bouton reste désactivé pendant le changement de page
      }
      submit.disabled = false;
      error.textContent = result.error;
      // Mauvais pseudo ou mauvais code : on vide le code, jamais le pseudo.
      const pins = form.querySelectorAll("input.pin");
      if (result.status === 401) {
        for (const pin of pins) pin.value = "";
        pins[0].focus();
      } else if (result.status === 409) {
        form.elements.nickname.focus();
      }
    });
  }

  const loginForm = $("login-form");
  wire({
    form: loginForm,
    error: $("login-error"),
    submit: $("login-submit"),
    url: "/api/auth/login",
    check: ({ nickname, pin }) => {
      if (!nickname) return [MESSAGES.nicknameMissing, loginForm.elements.nickname];
      if (!KikoApi.isPin(pin)) return [MESSAGES.pin, loginForm.elements.pin];
      return null;
    },
    body: ({ nickname, pin }) => ({ nickname, pin }),
  });

  const registerForm = $("register-form");
  wire({
    form: registerForm,
    error: $("register-error"),
    submit: $("register-submit"),
    url: "/api/auth/register",
    check: ({ nickname, pin, pin2, avatar, grade }) => {
      const fields = registerForm.elements;
      if (!NICKNAME_RE.test(nickname)) return [MESSAGES.nickname, fields.nickname];
      if (!KikoApi.isPin(pin)) return [MESSAGES.pin, fields.pin];
      if (pin !== pin2) return [MESSAGES.pinDifferent, fields.pin2];
      if (!avatar) return [MESSAGES.avatar, fields.avatar[0]];
      if (!grade) return [MESSAGES.grade, fields.grade[0]];
      return null;
    },
    body: ({ nickname, pin, avatar, grade }) => ({ nickname, pin, avatar, grade }),
  });
})();
