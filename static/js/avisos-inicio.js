// Avisos de meta no Início: o X fecha. Fica fechado neste aparelho até o aviso mudar
// (outro nível, como passar de 90% para estourar, ou a fatura seguinte).
(function () {
  "use strict";
  var CHAVE = "avisos-fechados";
  function lidos() {
    try { return JSON.parse(localStorage.getItem(CHAVE)) || []; } catch (e) { return []; }
  }
  function guardar(lista) {
    try { localStorage.setItem(CHAVE, JSON.stringify(lista.slice(-50))); } catch (e) { /* sem armazenamento: fecha só agora */ }
  }
  function arrumarCaixa(caixa) {
    if (caixa && !caixa.querySelector(".alerta-meta:not([hidden])")) caixa.hidden = true;
  }
  var fechados = lidos();
  document.querySelectorAll("[data-aviso]").forEach(function (aviso) {
    if (fechados.indexOf(aviso.getAttribute("data-aviso")) !== -1) aviso.hidden = true;
    aviso.querySelector(".fechar-mensagem").addEventListener("click", function () {
      aviso.hidden = true;
      var lista = lidos();
      lista.push(aviso.getAttribute("data-aviso"));
      guardar(lista);
      arrumarCaixa(aviso.parentNode);
    });
  });
  arrumarCaixa(document.querySelector(".avisos-inicio"));
})();
