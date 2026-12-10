// Início: modo de edição no estilo dos widgets do iPhone.
// - Segurar um gadget por meio segundo entra no modo de edição (ou o botão Editar).
// - No modo de edição os gadgets balançam; segurar e arrastar muda o lugar. Um gadget
//   pequeno pode ir para a esquerda ou para a direita, mesmo deixando espaço vazio.
// - As setas mudam a ordem; o "−" remove; "Adicionar gadget" abre a galeria.
// - "Pronto" salva a ordem e o lado dos pequenos na conta da pessoa.
(function () {
  "use strict";
  var grade = document.querySelector("[data-grade]");
  var barra = document.querySelector("[data-barra-personalizar]");
  var galeria = document.querySelector("[data-galeria]");
  if (!grade || !barra || !galeria) return;
  var estado = barra.querySelector("[data-estado]");
  var form = barra.querySelector("[data-form-layout]");
  var aviso = document.querySelector("[data-vazio]");

  function gadgets() { return Array.prototype.slice.call(grade.querySelectorAll("[data-gadget]")); }
  function pequeno(g) { return g.getAttribute("data-tamanho") === "p"; }
  function editando() { return grade.classList.contains("editando"); }

  function ladoAtual(g) {
    var r = g.getBoundingClientRect(), gr = grade.getBoundingClientRect();
    return r.left + r.width / 2 < gr.left + gr.width / 2 ? 1 : 2;
  }
  function fixarLado(g, col) {
    g.classList.remove("col-1", "col-2");
    if (col && pequeno(g)) g.classList.add("col-" + col);
  }

  function arrumar() {
    aviso.hidden = gadgets().length > 0;
    var algum = false;
    galeria.querySelectorAll("[data-grupo]").forEach(function (grupo) {
      var livres = grupo.querySelectorAll("[data-vaga]:not([hidden])").length;
      grupo.hidden = livres === 0;
      algum = algum || livres > 0;
    });
    galeria.querySelector("[data-galeria-vazia]").hidden = algum;
  }

  function editar(ligado) {
    if (ligado) {
      // Guarda o lado em que cada pequeno está agora, para nada pular ao mover outro.
      gadgets().forEach(function (g) { if (pequeno(g)) fixarLado(g, ladoAtual(g)); });
    }
    grade.classList.toggle("editando", ligado);
    barra.querySelector('[data-acao="personalizar"]').hidden = ligado;
    document.querySelectorAll("[data-grade] [data-so-editando], [data-barra-personalizar] [data-so-editando]")
      .forEach(function (el) { el.hidden = !ligado; });
    if (ligado) estado.textContent = "";
  }

  function enviar(campos) {
    var dados = new FormData(form);
    Object.keys(campos).forEach(function (k) { dados.append(k, campos[k]); });
    return fetch(form.action, { method: "POST", body: dados, credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error(); return r; });
  }

  function erro() {
    estado.classList.add("erro");
    estado.textContent = "Não deu para salvar. Confira a internet e tente de novo.";
  }

  function adicionar(vaga) {
    var g = vaga.querySelector("[data-gadget]");
    if (!g) return;
    g.querySelectorAll("[data-so-editando]").forEach(function (el) { el.hidden = false; });
    fixarLado(g, null);  // entra no primeiro espaço livre
    grade.appendChild(g);
    if (pequeno(g)) fixarLado(g, ladoAtual(g));
    vaga.hidden = true;
    arrumar();
    galeria.close();
    g.scrollIntoView({ block: "center", behavior: "smooth" });
  }

  function remover(g) {
    var vaga = galeria.querySelector('[data-vaga="' + g.getAttribute("data-gadget") + '"]');
    fixarLado(g, null);
    g.classList.remove("segurando", "arrastando");
    // Na galeria o gadget é só a prévia: sem setas nem "−".
    g.querySelectorAll("[data-so-editando]").forEach(function (el) { el.hidden = true; });
    vaga.insertBefore(g, vaga.querySelector(".galeria-nome"));
    vaga.hidden = false;
    arrumar();
  }

  barra.addEventListener("click", function (e) {
    var b = e.target.closest("[data-acao]");
    if (!b) return;
    var acao = b.getAttribute("data-acao");
    if (acao === "personalizar") editar(true);
    else if (acao === "galeria") galeria.showModal();
    else if (acao === "cancelar") location.reload();
    else if (acao === "restaurar") enviar({ restaurar: "1" }).then(function () { location.reload(); }, erro);
    else if (acao === "pronto") {
      var layout = gadgets().map(function (g) {
        var item = { id: g.getAttribute("data-gadget") };
        if (pequeno(g)) item.col = ladoAtual(g);
        return item;
      });
      b.disabled = true;
      enviar({ layout: JSON.stringify(layout) }).then(function () {
        editar(false);
        estado.classList.remove("erro");
        estado.textContent = "Início salvo.";
        setTimeout(function () { if (estado.textContent === "Início salvo.") estado.textContent = ""; }, 4000);
      }, erro).then(function () { b.disabled = false; });
    }
  });

  galeria.addEventListener("click", function (e) {
    if (e.target === galeria) { galeria.close(); return; }
    var b = e.target.closest("[data-acao]");
    if (!b) return;
    if (b.getAttribute("data-acao") === "fechar-galeria") galeria.close();
    else if (b.getAttribute("data-acao") === "adicionar") adicionar(b.closest("[data-vaga]"));
  });

  // Toques: setas e "−" no modo de edição; depois de segurar, o clique não abre o link.
  var ignorarClique = false;
  grade.addEventListener("click", function (e) {
    if (ignorarClique) { e.preventDefault(); e.stopPropagation(); ignorarClique = false; return; }
    if (!editando()) return;
    var g = e.target.closest("[data-gadget]");
    var b = e.target.closest("button[data-acao]");
    if (!g || !b) return;
    var lista = gadgets(), i = lista.indexOf(g);
    var acao = b.getAttribute("data-acao");
    if (acao === "remover") { remover(g); return; }
    if (acao === "subir" && i > 0) lista[i - 1].before(g);
    else if (acao === "descer" && i < lista.length - 1) lista[i + 1].after(g);
    else return;
    if (pequeno(g)) { fixarLado(g, null); fixarLado(g, ladoAtual(g)); }
    b.focus();
    g.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, true);

  // ---------- Segurar e arrastar ----------
  var SEGURAR_FORA = 500, SEGURAR_EDITANDO = 250, TOLERANCIA = 10;
  var ponteiro = null, tocado = null, inicio = null, timer = null, arrastado = null, rolagem = 0, ultimaTroca = 0;

  function cancelarEspera() {
    clearTimeout(timer);
    timer = null;
    if (tocado) tocado.classList.remove("segurando");
  }

  function comecarArraste() {
    if (!editando()) editar(true);
    arrastado = tocado;
    arrastado.classList.remove("segurando");
    arrastado.classList.add("arrastando");
    document.body.classList.add("arrastando-gadget");
    ignorarClique = true;
    try { grade.setPointerCapture(ponteiro); } catch (erro) { /* o dedo já saiu */ }
    if (navigator.vibrate) navigator.vibrate(15);
    requestAnimationFrame(rolar);
  }

  grade.addEventListener("pointerdown", function (e) {
    var g = e.target.closest("[data-gadget]");
    if (!g || e.target.closest("button, input, select, textarea") || (e.pointerType === "mouse" && e.button !== 0)) return;
    tocado = g;
    ponteiro = e.pointerId;
    inicio = { x: e.clientX, y: e.clientY };
    if (!editando()) g.classList.add("segurando");
    timer = setTimeout(comecarArraste, editando() ? SEGURAR_EDITANDO : SEGURAR_FORA);
  });

  // Onde o gadget arrastado deve ficar: depois de todos os que vêm antes do dedo,
  // na ordem de leitura, e (se for pequeno) do lado em que o dedo está.
  function posicionar(x, y) {
    var gr = grade.getBoundingClientRect();
    var col = x < gr.left + gr.width / 2 ? 1 : 2;
    var outros = gadgets().filter(function (g) { return g !== arrastado; });
    var antes = 0;
    outros.forEach(function (g) {
      var r = g.getBoundingClientRect();
      var naLinha = y >= r.top && y <= r.bottom;
      if (y > r.bottom || (naLinha && (pequeno(g) ? x > r.left + r.width / 2 : y > r.top + r.height / 2))) antes++;
    });
    var lista = gadgets(), atual = lista.indexOf(arrastado);
    var mesmoLugar = outros[antes - 1] === lista[atual - 1] && outros[antes] === lista[atual + 1];
    var mesmoLado = !pequeno(arrastado) || arrastado.classList.contains("col-" + col);
    if (mesmoLugar && mesmoLado) return;
    if (Date.now() - ultimaTroca < 120) return;  // evita tremer na divisa entre dois lugares
    ultimaTroca = Date.now();
    if (antes < outros.length) outros[antes].before(arrastado); else grade.appendChild(arrastado);
    fixarLado(arrastado, col);
  }

  grade.addEventListener("pointermove", function (e) {
    if (arrastado) {
      e.preventDefault();
      rolagem = e.clientY < 80 ? -12 : e.clientY > window.innerHeight - 130 ? 12 : 0;
      posicionar(e.clientX, e.clientY);
    } else if (timer && (Math.abs(e.clientX - inicio.x) > TOLERANCIA || Math.abs(e.clientY - inicio.y) > TOLERANCIA)) {
      cancelarEspera();  // mexeu antes da hora: é rolagem da tela, não arraste
    }
  });

  // No iPhone, só impedindo o touchmove a tela para de rolar enquanto se arrasta.
  grade.addEventListener("touchmove", function (e) { if (arrastado) e.preventDefault(); }, { passive: false });
  grade.addEventListener("contextmenu", function (e) { if (timer || arrastado) e.preventDefault(); });

  function soltar() {
    cancelarEspera();
    if (arrastado) {
      arrastado.classList.remove("arrastando");
      document.body.classList.remove("arrastando-gadget");
      setTimeout(function () { ignorarClique = false; }, 50);
    }
    arrastado = null;
    tocado = null;
    rolagem = 0;
  }
  grade.addEventListener("pointerup", soltar);
  grade.addEventListener("pointercancel", soltar);
  window.addEventListener("pointerup", soltar);

  function rolar() {
    if (!arrastado) return;
    if (rolagem) window.scrollBy(0, rolagem);
    requestAnimationFrame(rolar);
  }
})();
