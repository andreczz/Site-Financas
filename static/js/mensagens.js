// Avisos do topo: os de sucesso e informação somem sozinhos depois de alguns segundos.
// Erros e alertas ficam até a pessoa fechar, para não sumirem antes de serem lidos.
(function () {
  "use strict";
  var TEMPO = 5000;
  var reduzir = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function fechar(item) {
    if (item.classList.contains("saindo")) return;
    item.classList.add("saindo");
    setTimeout(function () {
      var lista = item.parentNode;
      item.remove();
      if (lista && !lista.children.length) lista.remove();
    }, reduzir ? 0 : 250);
  }

  document.querySelectorAll(".mensagem").forEach(function (item) {
    var botao = item.querySelector(".fechar-mensagem");
    if (botao) botao.addEventListener("click", function () { fechar(item); });
    var nivel = item.getAttribute("data-nivel");
    if (nivel === "success" || nivel === "info") {
      var timer = setTimeout(function () { fechar(item); }, TEMPO);
      // Se a pessoa tocar ou passar o mouse, o aviso espera ela terminar de ler.
      item.addEventListener("pointerenter", function () { clearTimeout(timer); });
      item.addEventListener("pointerleave", function () { timer = setTimeout(function () { fechar(item); }, 2000); });
    }
  });
})();
