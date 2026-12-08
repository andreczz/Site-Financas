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

    // Só mostra o número na prévia quando é um dia possível.
    function numero(nome) {
      var el = campo(nome);
      var v = el.value.trim(), n = parseInt(v, 10), limite = parseInt(el.getAttribute("data-limite"), 10) || 31;
      return /^\d+$/.test(v) && n >= 1 && n <= limite ? String(n) : "";
    }

    var tipo = marcado("tipo_fechamento") || "dia";
    if (tipo === "antes") {
      var n = numero("dias_antes_vencimento");
      texto("fecha", (n || "–") + " dias antes");
    } else {
      texto("fecha", "dia " + (numero("dia_fechamento") || "–"));
    }
    texto("vence", numero("dia_vencimento") || "–");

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

  // Aviso da troca de datas: pergunta ao servidor a partir de qual fatura as datas digitadas valem.
  var aviso = form.querySelector("[data-aviso-datas]");
  var CAMPOS_DATA = ["tipo_fechamento", "dia_fechamento", "dias_antes_vencimento", "dia_vencimento", "compras_no_dia_do_fechamento"];
  var espera = null, ultimaConsulta = "";
  function consultarAviso() {
    if (!aviso || !window.fetch) return;
    var params = new URLSearchParams();
    CAMPOS_DATA.forEach(function (nome) {
      var valor = (nome === "tipo_fechamento" || nome === "compras_no_dia_do_fechamento") ? marcado(nome) : campo(nome).value.trim();
      params.set(nome, valor);
    });
    var consulta = params.toString();
    if (consulta === ultimaConsulta) return;
    ultimaConsulta = consulta;
    fetch(aviso.getAttribute("data-url") + "?" + consulta, { credentials: "same-origin", headers: { "Accept": "application/json" } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (dados) {
        if (dados && typeof dados.texto === "string" && consulta === ultimaConsulta) aviso.textContent = dados.texto;
      })
      .catch(function () { /* sem rede: mantém o texto anterior */ });
  }
  function aoMudar(evento) {
    atualizar();
    if (evento && evento.target && CAMPOS_DATA.indexOf(evento.target.name) !== -1) {
      clearTimeout(espera);
      espera = setTimeout(consultarAviso, 350);
    }
  }

  form.addEventListener("input", aoMudar);
  form.addEventListener("change", aoMudar);
  atualizar();
})();
