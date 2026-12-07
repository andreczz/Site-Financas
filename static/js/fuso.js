// Preenche o fuso horário do celular no formulário de registro.
// Assim a data das compras sem data informada segue o relógio da pessoa.
// Não usa localização: só o fuso que o próprio aparelho já informa.
(function () {
  "use strict";
  var campo = document.querySelector('input[name="fuso"]');
  if (!campo) return;
  try {
    campo.value = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
  } catch (erro) {
    campo.value = "";
  }
})();
