// Parcelas em andamento: ao trocar o cartão, mostra as datas de vencimento dele
// e só pergunta a fatura quando há uma que já fechou e ainda não venceu.
(function () {
  "use strict";
  var dados = document.getElementById("opcoes-fatura");
  var cartao = document.getElementById("id_cartao");
  var pergunta = document.querySelector("[data-pergunta-fatura]");
  if (!dados || !cartao || !pergunta || cartao.tagName !== "SELECT") return;
  var opcoes = JSON.parse(dados.textContent);

  cartao.addEventListener("change", function () {
    var atual = opcoes.find(function (o) { return String(o.cartao) === cartao.value; });
    if (!atual) return;
    pergunta.querySelector('[data-vencimento="fechada"]').textContent = atual.fechada;
    pergunta.querySelector('[data-vencimento="aberta"]').textContent = atual.aberta;
    pergunta.hidden = !atual.fechada;
    pergunta.querySelectorAll("input[type=radio]").forEach(function (r) { r.checked = false; });
  });
})();
