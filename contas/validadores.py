"""Regras de senha, com mensagens no tom do app.

As mesmas regras aparecem na lista ao vivo da tela (static/js/senha.js).
Se mudar uma, mude a outra.
"""

import string

from django.contrib.auth import password_validation as pv
from django.core.exceptions import ValidationError

SIMBOLOS = set(string.punctuation) | set("¡¿ªº°§¨´`~^")


class ParecidaComEmailValidator(pv.UserAttributeSimilarityValidator):
    def get_error_message(self):
        return "A senha é muito parecida com o seu e-mail."

    def get_help_text(self):
        return "Não pode ser parecida com o seu e-mail."


class TamanhoMinimoValidator(pv.MinimumLengthValidator):
    def get_error_message(self):
        return f"A senha precisa ter pelo menos {self.min_length} caracteres."

    def get_help_text(self):
        return f"Pelo menos {self.min_length} caracteres."


class SenhaComumValidator(pv.CommonPasswordValidator):
    def get_error_message(self):
        return "Essa senha é muito fraca. Tente uma mais forte, misturando letras, números e símbolos."

    def get_help_text(self):
        return "Não pode ser uma senha muito usada."


class SoNumerosValidator(pv.NumericPasswordValidator):
    def get_error_message(self):
        return "A senha não pode ter só números."

    def get_help_text(self):
        return "Não pode ter só números."


class SimboloValidator:
    def validate(self, password, user=None):
        if not any(c in SIMBOLOS for c in password):
            raise ValidationError(
                "A senha precisa ter pelo menos um símbolo, como ! @ # $ %.", code="password_no_symbol"
            )

    def get_help_text(self):
        return "Pelo menos um símbolo, como ! @ # $ %."
