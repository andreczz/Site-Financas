// Início: modo Personalizar. Reordena os gadgets (arrastando pela alça ou pelas setas),
// muda o tamanho e mostra ou esconde cada um. "Pronto" salva na conta da pessoa.
(function () {
  "use strict";
  var grade = document.querySelector("[data-grade]");
  var barra = document.querySelector("[data-barra-personalizar]");
  if (!grade || !barra) return;
  var estado = barra.querySelector("[data-estado]");
  var form = barra.querySelector("[data-form-layout]");

  function gadgets() { return Array.prototype.slice.call(grade.querySelectorAll("[data-gadget]")); }
  function tamanho(g) { return g.classList.contains("tam-p") ? "p" : g.classList.contains("tam-g") ? "g" : "m"; }

  // Um pequeno sem outro pequeno ao lado ocupa a largura toda (mesma regra do servidor).
  function marcarSozinhos() {
    var visiveis = gadgets().filter(function (g) { return !g.classList.contains("oculto"); });
    for (var i = 0; i < visiveis.length; i++) {
      var g = visiveis[i];
      g.classList.remove("sozinho");
      if (tamanho(g) !== "p") continue;
      var prox = visiveis[i + 1];
      if (prox && tamanho(prox) === "p") { prox.classList.remove("sozinho"); i++; continue; }
      g.classList.add("sozinho");
    }
  }

  function editar(ligado) {
    grade.classList.toggle("editando", ligado);
    barra.querySelector('[data-acao="personalizar"]').hidden = ligado;
    document.querySelectorAll("[data-so-editando]").forEach(function (el) { el.hidden = !ligado; });
    if (ligado) estado.textContent = "";
  }

  function enviar(layout) {
    var dados = new FormData(form);
    dados.append("layout", JSON.stringify(layout));
    return fetch(form.action, { method: "POST", body: dados, credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error(); return r; });
  }

  function erro() {
    estado.classList.add("erro");
    estado.textContent = "Não deu para salvar. Confira a internet e tente de novo.";
  }

  barra.addEventListener("click", function (e) {
    var b = e.target.closest("[data-acao]");
    if (!b) return;
    var acao = b.getAttribute("data-acao");
    if (acao === "personalizar") editar(true);
    else if (acao === "cancelar") location.reload();
    else if (acao === "restaurar") enviar([]).then(function () { location.reload(); }, erro);
    else if (acao === "pronto") {
      var layout = gadgets().map(function (g) {
        return { id: g.getAttribute("data-gadget"), tamanho: tamanho(g), visivel: !g.classList.contains("oculto") };
      });
      b.disabled = true;
      enviar(layout).then(function () {
        editar(false);
        estado.classList.remove("erro");
        estado.textContent = "Início salvo.";
      }, erro).then(function () { b.disabled = false; });
    }
  });

  grade.addEventListener("click", function (e) {
    if (!grade.classList.contains("editando")) return;
    var g = e.target.closest("[data-gadget]");
    var b = e.target.closest("button");
    if (!g || !b) return;
    var lista = gadgets(), i = lista.indexOf(g);
    var acao = b.getAttribute("data-acao");
    if (acao === "subir" && i > 0) lista[i - 1].before(g);
    else if (acao === "descer" && i < lista.length - 1) lista[i + 1].after(g);
    else if (acao === "visivel") {
      var oculto = g.classList.toggle("oculto");
      b.setAttribute("aria-pressed", oculto ? "false" : "true");
    } else if (b.hasAttribute("data-tamanho")) {
      var t = b.getAttribute("data-tamanho");
      g.classList.remove("tam-p", "tam-m", "tam-g");
      g.classList.add("tam-" + t);
      b.parentNode.querySelectorAll("button").forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
    } else return;
    marcarSozinhos();
    if (acao === "subir" || acao === "descer") {
      b.focus();
      g.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  });

  // Arrastar pela alça: funciona com o dedo e com o mouse.
  var arrastado = null, rolagem = 0;
  grade.addEventListener("pointerdown", function (e) {
    var alca = e.target.closest(".g-alca");
    if (!alca || !grade.classList.contains("editando")) return;
    e.preventDefault();
    arrastado = alca.closest("[data-gadget]");
    arrastado.classList.add("arrastando");
    document.body.classList.add("arrastando-gadget");
    alca.setPointerCapture(e.pointerId);
  });
  grade.addEventListener("pointermove", function (e) {
    if (!arrastado) return;
    e.preventDefault();
    rolagem = e.clientY < 70 ? -12 : e.clientY > window.innerHeight - 110 ? 12 : 0;
    var sob = document.elementFromPoint(e.clientX, e.clientY);
    var alvo = sob && sob.closest("[data-gadget]");
    if (!alvo || alvo === arrastado || !grade.contains(alvo)) return;
    var r = alvo.getBoundingClientRect();
    var lado = tamanho(alvo) === "p" && !alvo.classList.contains("sozinho") && !alvo.classList.contains("oculto");
    var antes = lado ? e.clientX < r.left + r.width / 2 : e.clientY < r.top + r.height / 2;
    if (antes) alvo.before(arrastado); else alvo.after(arrastado);
    marcarSozinhos();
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
  // Perto da borda da tela, rola sozinho enquanto arrasta.
  function rolar() {
    if (!arrastado) return;
    if (rolagem) window.scrollBy(0, rolagem);
    requestAnimationFrame(rolar);
  }
  grade.addEventListener("pointerdown", function () { if (arrastado) requestAnimationFrame(rolar); });
})();
