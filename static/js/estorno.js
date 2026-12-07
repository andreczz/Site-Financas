// Mostra a data do estorno só quando ele já apareceu na fatura.
(function () {
  var form = document.querySelector("form[data-estorno]");
  if (!form) return;
  function atualizar() {
    var marcada = form.querySelector('input[name="situacao"]:checked');
    var situacao = marcada ? marcada.value : "pendente";
    form.querySelectorAll("[data-situacao]").forEach(function (el) {
      el.hidden = el.getAttribute("data-situacao") !== situacao;
    });
  }
  form.addEventListener("change", function (e) {
    if (e.target.name === "situacao") atualizar();
  });
  atualizar();
})();
