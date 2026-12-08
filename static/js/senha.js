// Campos de senha: botão de mostrar/ocultar, aviso de Caps Lock e,
// nas telas de senha nova, a lista de requisitos que se atualiza enquanto a pessoa digita.
// As regras espelham contas/validadores.py; quem decide de verdade é o servidor.
(function () {
  "use strict";

  var OLHO = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/></svg>';
  var OLHO_FECHADO = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 3.5l17 17"/><path d="M10.6 5.6A9.6 9.6 0 0 1 12 5.5c6 0 9.5 6.5 9.5 6.5a17 17 0 0 1-2.6 3.4M6.4 6.9C3.9 8.6 2.5 12 2.5 12S6 18.5 12 18.5c1.6 0 3-.4 4.2-1"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg>';
  var MIN = 10;
  var SIMBOLO = /[!-\/:-@\[-`{-~¡¿ªº°§¨´]/;

  function criar(tag, classe, texto) {
    var el = document.createElement(tag);
    if (classe) el.className = classe;
    if (texto) el.textContent = texto;
    return el;
  }

  // ---------- Mostrar/ocultar e Caps Lock ----------
  function prepararCampo(input) {
    var caixa = criar("span", "entrada-senha");
    input.parentNode.insertBefore(caixa, input);
    caixa.appendChild(input);

    var botao = criar("button", "mostrar-senha");
    botao.type = "button";
    function desenhar() {
      var visivel = input.type === "text";
      botao.innerHTML = visivel ? OLHO_FECHADO : OLHO;
      botao.setAttribute("aria-label", visivel ? "Ocultar senha" : "Mostrar senha");
      botao.setAttribute("aria-pressed", visivel ? "true" : "false");
    }
    botao.addEventListener("click", function () {
      input.type = input.type === "password" ? "text" : "password";
      desenhar();
      input.focus();
    });
    desenhar();
    caixa.appendChild(botao);

    var caps = criar("p", "aviso-caps", "Caps Lock está ligado.");
    caps.hidden = true;
    caixa.parentNode.insertBefore(caps, caixa.nextSibling);
    function verCaps(e) {
      if (e.getModifierState) caps.hidden = !e.getModifierState("CapsLock");
    }
    input.addEventListener("keydown", verCaps);
    input.addEventListener("keyup", verCaps);
    input.addEventListener("blur", function () { caps.hidden = true; });

    // Ao enviar, a senha volta a ficar oculta (o navegador não guarda o texto aberto).
    if (input.form) input.form.addEventListener("submit", function () { input.type = "password"; });
  }

  // ---------- Parecida com o e-mail (aproxima o que o servidor faz) ----------
  function maiorTrecho(a, b) {
    var melhor = [0, 0, 0];
    for (var i = 0; i < a.length; i++) {
      for (var j = 0; j < b.length; j++) {
        var k = 0;
        while (i + k < a.length && j + k < b.length && a[i + k] === b[j + k]) k++;
        if (k > melhor[2]) melhor = [i, j, k];
      }
    }
    return melhor;
  }
  function iguais(a, b) {
    if (!a || !b) return 0;
    var m = maiorTrecho(a, b);
    if (!m[2]) return 0;
    return m[2] + iguais(a.slice(0, m[0]), b.slice(0, m[1])) +
      iguais(a.slice(m[0] + m[2]), b.slice(m[1] + m[2]));
  }
  function parecida(senha, email) {
    if (!email || !senha) return false;
    senha = senha.toLowerCase();
    var partes = [email.toLowerCase()].concat(email.toLowerCase().split(/[^a-z0-9à-ú]+/));
    return partes.some(function (p) {
      return p && (2 * iguais(senha, p)) / (senha.length + p.length) >= 0.7;
    });
  }

  // ---------- Lista de requisitos ----------
  function prepararLista(nova, repetir, emailDe) {
    var regras = [
      { texto: "Pelo menos " + MIN + " caracteres", ver: function (s) { return s.length >= MIN ? "ok" : "falta"; } },
      { texto: "Pelo menos um símbolo, como ! @ # $ %", ver: function (s) { return SIMBOLO.test(s) ? "ok" : "falta"; } },
      { texto: "Não pode ter só números", ver: function (s) { return !s ? "falta" : /^\d+$/.test(s) ? "erro" : "ok"; } },
      { texto: "Não pode ser parecida com o seu e-mail", ver: function (s) { return !s ? "falta" : parecida(s, emailDe()) ? "erro" : "ok"; } },
      { texto: "Não pode ser uma senha muito usada (conferido ao enviar)", ver: function () { return "neutro"; } },
    ];
    if (repetir) {
      regras.push({ texto: "As duas senhas iguais", ver: function (s) {
        if (!repetir.value) return "falta";
        return repetir.value === s ? "ok" : "erro";
      } });
    }

    var lista = criar("ul", "requisitos");
    lista.id = nova.id + "_requisitos";
    var itens = regras.map(function (r) {
      var li = criar("li", "requisito falta");
      li.appendChild(criar("span", "marca"));
      var texto = criar("span", "", r.texto);
      li.appendChild(texto);
      var estado = criar("span", "visualmente-oculto");
      li.appendChild(estado);
      lista.appendChild(li);
      return { li: li, estado: estado, regra: r };
    });

    // Troca a lista fixa do servidor (que fica para quem não tem JavaScript) pela lista ao vivo.
    var fixa = document.getElementById(nova.id + "_helptext");
    var caixa = nova.closest(".entrada-senha") || nova;
    if (fixa) fixa.hidden = true;
    caixa.parentNode.insertBefore(lista, caixa.nextSibling.nextSibling);
    nova.setAttribute("aria-describedby", lista.id);

    var NOMES = { ok: "atendido", erro: "não atendido", falta: "pendente", neutro: "" };
    function atualizar() {
      var s = nova.value;
      itens.forEach(function (it) {
        var e = it.regra.ver(s);
        it.li.className = "requisito " + e;
        it.estado.textContent = NOMES[e] ? " (" + NOMES[e] + ")" : "";
      });
    }
    nova.addEventListener("input", atualizar);
    if (repetir) repetir.addEventListener("input", atualizar);
    atualizar();
  }

  document.querySelectorAll('input[type="password"]').forEach(prepararCampo);

  var nova = document.querySelector('input[name="password1"]');
  if (nova) {
    var repetir = document.querySelector('input[name="password2"]');
    var campoEmail = document.querySelector('input[name="email"]');
    prepararLista(nova, repetir, function () {
      return campoEmail ? campoEmail.value : document.body.dataset.email || "";
    });
  }
})();
