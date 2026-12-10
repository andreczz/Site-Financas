// Início: modo Editar, no estilo dos widgets do iPhone. Os gadgets mudam de lugar
// arrastando pela alça ou pelas setas, saem pelo "−" e entram pela galeria.
// "Pronto" salva a ordem na conta da pessoa.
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

  // Um pequeno sem outro pequeno ao lado ocupa a largura toda (mesma regra do servidor).
  function arrumar() {
    var lista = gadgets();
    for (var i = 0; i < lista.length; i++) {
      var g = lista[i];
      g.classList.remove("sozinho");
      if (!pequeno(g)) continue;
      if (lista[i + 1] && pequeno(lista[i + 1])) { lista[i + 1].classList.remove("sozinho"); i++; continue; }
      g.classList.add("sozinho");
    }
    aviso.hidden = lista.length > 0;
    var algum = false;
    galeria.querySelectorAll("[data-grupo]").forEach(function (grupo) {
      var livres = grupo.querySelectorAll("[data-vaga]:not([hidden])").length;
      grupo.hidden = livres === 0;
      algum = algum || livres > 0;
    });
    galeria.querySelector("[data-galeria-vazia]").hidden = algum;
  }

  function editar(ligado) {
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

  // Galeria: o gadget sai da vaga e entra no fim do Início (o primeiro espaço livre).
  function adicionar(vaga) {
    var g = vaga.querySelector("[data-gadget]");
    if (!g) return;
    g.querySelectorAll("[data-so-editando]").forEach(function (el) { el.hidden = false; });
    grade.appendChild(g);
    vaga.hidden = true;
    arrumar();
    galeria.close();
    g.scrollIntoView({ block: "center", behavior: "smooth" });
  }

  function remover(g) {
    var vaga = galeria.querySelector('[data-vaga="' + g.getAttribute("data-gadget") + '"]');
    g.classList.remove("sozinho");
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
      var ids = gadgets().map(function (g) { return g.getAttribute("data-gadget"); });
      b.disabled = true;
      enviar({ layout: JSON.stringify(ids) }).then(function () {
        editar(false);
        estado.classList.remove("erro");
        estado.textContent = "Início salvo.";
      }, erro).then(function () { b.disabled = false; });
    }
  });

  galeria.addEventListener("click", function (e) {
    if (e.target === galeria) { galeria.close(); return; }  // toque fora do painel
    var b = e.target.closest("[data-acao]");
    if (!b) return;
    if (b.getAttribute("data-acao") === "fechar-galeria") galeria.close();
    else if (b.getAttribute("data-acao") === "adicionar") adicionar(b.closest("[data-vaga]"));
  });

  grade.addEventListener("click", function (e) {
    if (!grade.classList.contains("editando")) return;
    var g = e.target.closest("[data-gadget]");
    var b = e.target.closest("button[data-acao]");
    if (!g || !b) return;
    var lista = gadgets(), i = lista.indexOf(g);
    var acao = b.getAttribute("data-acao");
    if (acao === "remover") { remover(g); return; }
    if (acao === "subir" && i > 0) lista[i - 1].before(g);
    else if (acao === "descer" && i < lista.length - 1) lista[i + 1].after(g);
    else return;
    arrumar();
    b.focus();
    g.scrollIntoView({ block: "nearest", behavior: "smooth" });
  });

  // Arrastar pela alça, com o dedo ou o mouse. Os outros gadgets se reorganizam na hora.
  var arrastado = null, rolagem = 0;
  function rolar() {
    if (!arrastado) return;
    if (rolagem) window.scrollBy(0, rolagem);
    requestAnimationFrame(rolar);
  }
  grade.addEventListener("pointerdown", function (e) {
    var alca = e.target.closest(".g-alca");
    if (!alca || !grade.classList.contains("editando")) return;
    e.preventDefault();
    arrastado = alca.closest("[data-gadget]");
    arrastado.classList.add("arrastando");
    document.body.classList.add("arrastando-gadget");
    alca.setPointerCapture(e.pointerId);
    requestAnimationFrame(rolar);
  });
  grade.addEventListener("pointermove", function (e) {
    if (!arrastado) return;
    e.preventDefault();
    rolagem = e.clientY < 70 ? -12 : e.clientY > window.innerHeight - 110 ? 12 : 0;
    var sob = document.elementFromPoint(e.clientX, e.clientY);
    var alvo = sob && sob.closest("[data-gadget]");
    if (!alvo || alvo === arrastado || !grade.contains(alvo)) return;
    var r = alvo.getBoundingClientRect();
    var lado = pequeno(alvo) && !alvo.classList.contains("sozinho");
    var antes = lado ? e.clientX < r.left + r.width / 2 : e.clientY < r.top + r.height / 2;
    if (antes) alvo.before(arrastado); else alvo.after(arrastado);
    arrumar();
  });
  function soltar() {
    if (!arrastado) return;
    arrastado.classList.remove("arrastando");
    document.body.classList.remove("arrastando-gadget");
    arrastado = null;
    rolagem = 0;
  }
  grade.addEventListener("pointerup", soltar);
  grade.addEventListener("pointercancel", soltar);
})();
