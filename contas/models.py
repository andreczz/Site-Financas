"""Usuário do sistema, identificado pelo e-mail (sem nome de usuário)."""

from zoneinfo import available_timezones

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.exceptions import ValidationError
from django.db import models


class GerenciadorUsuarios(BaseUserManager):
    use_in_migrations = True

    def _criar(self, email, password, **campos):
        if not email:
            raise ValueError("O e-mail é obrigatório.")
        usuario = self.model(email=self.normalize_email(email).lower(), **campos)
        usuario.set_password(password)  # Argon2id; senha vazia vira 'inutilizável'
        usuario.save(using=self._db)
        return usuario

    def create_user(self, email, password=None, **campos):
        campos.setdefault("is_staff", False)
        campos.setdefault("is_superuser", False)
        return self._criar(email, password, **campos)

    def create_superuser(self, email, password=None, **campos):
        campos.update(is_staff=True, is_superuser=True)
        return self._criar(email, password, **campos)


FUSO_PADRAO = "America/Sao_Paulo"


def validar_fuso(valor: str) -> None:
    if valor not in available_timezones():
        raise ValidationError("Fuso horário inválido.")


class Usuario(AbstractUser):
    username = None
    email = models.EmailField("e-mail", unique=True)
    # Fuso do celular da pessoa: define a data das compras registradas sem data.
    fuso_horario = models.CharField(
        "fuso horário", max_length=64, default=FUSO_PADRAO, validators=[validar_fuso]
    )
    # Gadgets do Início na ordem escolhida: [{"id", "tamanho", "visivel"}]. Vazio = padrão.
    layout_inicio = models.JSONField("layout do Início", default=list, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = GerenciadorUsuarios()

    class Meta:
        verbose_name = "usuário"
        verbose_name_plural = "usuários"

    def __str__(self) -> str:
        return self.email
