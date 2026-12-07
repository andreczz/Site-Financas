// Atualiza a prévia do cartão enquanto a pessoa digita. Só muda texto (textContent),
// nunca HTML, então nada digitado vira código na página.
(function () {
  "use strict";
  var previa = document.getElementById("previa-cartao");
  if (!previa) return;
  var ligacoes = { apelido: "apelido", instituicao: "banco", dia_fechamento: "fecha", dia_vencimento: "vence" };
  var reserva = { apelido: "apelido", banco: "Banco", fecha: "–", vence: "–" };
  Object.keys(ligacoes).forEach(function (nome) {
    var campo = document.querySelector('[name="' + nome + '"]');
    var alvo = previa.querySelector('[data-previa="' + ligacoes[nome] + '"]');
    if (!campo || !alvo) return;
    campo.addEventListener("input", function () {
      var valor = campo.value.trim();
      if (nome === "apelido") valor = valor.toLowerCase().replace(/^@+/, "").replace(/\s+/g, "-").slice(0, 30);
      alvo.textContent = valor || reserva[ligacoes[nome]];
    });
  });
})();
