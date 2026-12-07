// Formulário do cartão: atualiza a prévia enquanto a pessoa preenche e mostra
// só os campos que fazem sentido (nome do banco só para "Outro"; dia do
// fechamento ou "dias antes", conforme a escolha). Só muda texto e classes,
// nunca HTML, então nada digitado vira código na página.
(function () {
  "use strict";
  var form = document.getElementById("form-cartao");
  var previa = document.getElementById("previa-cartao");
  if (!form || !previa) return;

  function campo(nome) { return form.querySelector('[name="' + nome + '"]'); }
  function marcado(nome) {
    var el = form.querySelector('[name="' + nome + '"]:checked');
    return el ? el.value : "";
  }
  function alvo(nome) { return previa.querySelector('[data-previa="' + nome + '"]'); }
  function texto(nome, valor) { var el = alvo(nome); if (el) el.textContent = valor; }

  var texturas = {};
  (previa.dataset.texturas || "").split(",").forEach(function (par) {
    var p = par.split(":"); if (p.length === 2) texturas[p[0]] = p[1];
  });
  var claras = (previa.dataset.claras || "").split(",");

  function trocarClasses(el, cor, textura) {
    var manter = el.className.split(/\s+/).filter(function (c) {
      return c && c.indexOf("cor-") !== 0 && c.indexOf("tex-") !== 0 && c !== "claro";
    });
    manter.push("cor-" + cor);
    if (textura) manter.push("tex-" + textura);
    if (claras.indexOf(cor) !== -1) manter.push("claro");
    el.className = manter.join(" ");
  }

  function atualizar() {
    var banco = campo("banco") ? campo("banco").value : "";
    var nomeBanco = "";
    if (campo("banco") && banco && banco !== "outro") {
      nomeBanco = campo("banco").options[campo("banco").selectedIndex].text;
    } else if (campo("instituicao")) {
      nomeBanco = campo("instituicao").value.trim();
    }
    texto("banco", nomeBanco || "Banco");

    var apelido = campo("apelido") ? campo("apelido").value.trim().toLowerCase().replace(/^@+/, "").replace(/\s+/g, "-").slice(0, 30) : "";
    texto("apelido", apelido || "apelido");

    var tipo = marcado("tipo_fechamento") || "dia";
    if (tipo === "antes") {
      var n = campo("dias_antes_vencimento").value.trim();
      texto("fecha", (n || "–") + " dias antes");
    } else {
      texto("fecha", "dia " + (campo("dia_fechamento").value.trim() || "–"));
    }
    texto("vence", campo("dia_vencimento").value.trim() || "–");

    var corBanco = banco || "outro";
    var cor = marcado("cor") || corBanco;
    var textura = marcado("textura") || texturas[corBanco] || "lisa";
    trocarClasses(previa, cor, textura);
    var amostraBanco = form.querySelector("[data-cor-do-banco]");
    if (amostraBanco) trocarClasses(amostraBanco, corBanco, "");

    var soOutro = form.querySelector("[data-so-outro]");
    if (soOutro) soOutro.hidden = !!banco && banco !== "outro";
    form.querySelectorAll("[data-tipo]").forEach(function (el) {
      el.hidden = el.getAttribute("data-tipo") !== tipo;
    });
  }

  form.addEventListener("input", atualizar);
  form.addEventListener("change", atualizar);
  atualizar();
})();
