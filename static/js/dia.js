// Campos de dia do cartão: só números, no máximo 2 dígitos, aviso na hora quando o valor
// não é possível, e um calendário de 1 a 31 para escolher tocando.
// O servidor confere tudo de novo ao salvar.
(function () {
  "use strict";

  function mensagem(input) {
    var limite = parseInt(input.getAttribute("data-limite"), 10);
    var v = input.value;
    if (!v) return "";
    var n = parseInt(v, 10);
    if (n >= 1 && n <= limite) return "";
    return input.getAttribute("data-tipo-numero") === "dias"
      ? "Use um número de 1 a " + limite + "."
      : "Selecione um dia entre 01 e " + limite + ".";
  }

  function mostrarErro(input, texto) {
    var campo = input.closest(".campo");
    var aviso = campo.querySelector(".erro-ao-vivo");
    // Erros vindos do servidor somem quando a pessoa corrige o valor.
    campo.querySelectorAll(".erro-campo:not(.erro-ao-vivo)").forEach(function (e) { e.remove(); });
    aviso.textContent = texto;
    aviso.hidden = !texto;
    campo.classList.toggle("com-erro", !!texto);
    input.setAttribute("aria-invalid", texto ? "true" : "false");
  }

  function avisar(input) {
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }

  document.querySelectorAll("input[data-limite]").forEach(function (input) {
    input.addEventListener("input", function () {
      var limpo = input.value.replace(/\D/g, "").slice(0, 2);
      if (limpo !== input.value) input.value = limpo;
      mostrarErro(input, mensagem(input));
    });
  });

  // ---------- Calendário ----------
  var aberto = null;

  function fecharCalendario() {
    if (!aberto) return;
    aberto.painel.hidden = true;
    aberto.botao.setAttribute("aria-expanded", "false");
    aberto = null;
  }

  document.querySelectorAll(".abrir-calendario").forEach(function (botao) {
    var painel = document.getElementById(botao.getAttribute("aria-controls"));
    var input = botao.parentNode.querySelector("input");
    if (!painel || !input) return;

    var grade = document.createElement("div");
    grade.className = "grade-dias";
    for (var d = 1; d <= 31; d++) {
      var dia = document.createElement("button");
      dia.type = "button";
      dia.className = "dia";
      dia.textContent = d;
      dia.setAttribute("data-dia", d);
      grade.appendChild(dia);
    }
    var nota = document.createElement("p");
    nota.className = "nota-dias";
    nota.textContent = "Escolheu 29, 30 ou 31? Nos meses que não têm esse dia, como fevereiro, o app usa o último dia do mês.";
    painel.appendChild(grade);
    painel.appendChild(nota);

    grade.addEventListener("click", function (e) {
      var alvo = e.target.closest(".dia");
      if (!alvo) return;
      input.value = alvo.getAttribute("data-dia");
      mostrarErro(input, "");
      avisar(input);
      fecharCalendario();
      botao.focus();
    });

    botao.addEventListener("click", function (e) {
      e.stopPropagation();
      var jaAberto = aberto && aberto.painel === painel;
      fecharCalendario();
      if (jaAberto) return;
      grade.querySelectorAll(".dia").forEach(function (b) {
        var escolhido = b.getAttribute("data-dia") === input.value.replace(/^0/, "");
        b.classList.toggle("escolhido", escolhido);
        b.setAttribute("aria-pressed", escolhido ? "true" : "false");
      });
      painel.hidden = false;
      botao.setAttribute("aria-expanded", "true");
      aberto = { painel: painel, botao: botao };
      var foco = grade.querySelector(".escolhido") || grade.querySelector(".dia");
      foco.focus();
    });
  });

  document.addEventListener("click", function (e) {
    if (aberto && !aberto.painel.contains(e.target)) fecharCalendario();
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && aberto) {
      var b = aberto.botao;
      fecharCalendario();
      b.focus();
    }
  });
})();
