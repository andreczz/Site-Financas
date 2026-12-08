// Contagem regressiva do código de confirmação de e-mail.
(function () {
  "use strict";
  var aviso = document.querySelector(".prazo-codigo[data-segundos]");
  if (!aviso) return;
  var fim = Date.now() + parseInt(aviso.getAttribute("data-segundos"), 10) * 1000;
  var relogio = aviso.querySelector("strong");

  function tique() {
    var falta = Math.max(0, Math.round((fim - Date.now()) / 1000));
    if (falta === 0) {
      aviso.classList.add("expirado");
      aviso.textContent = "Este código expirou. Peça um novo código abaixo ou entre de novo com seu e-mail e senha.";
      return;
    }
    var m = Math.floor(falta / 60), s = falta % 60;
    relogio.textContent = m + ":" + (s < 10 ? "0" : "") + s;
    if (falta <= 60) aviso.classList.add("acabando");
    setTimeout(tique, 1000);
  }
  tique();
})();
