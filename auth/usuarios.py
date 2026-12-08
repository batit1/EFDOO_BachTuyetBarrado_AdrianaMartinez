"""Identidad y autenticación: cada usuario gestiona exclusivamente su huerto."""
import hashlib
import hmac
import os
import re

from core.excepciones import CredencialesInvalidasError, RegistroInvalidoError
from db.repositorio import Repositorio


class Usuario:
    def __init__(self, nombre: str):
        self._nombre = nombre

    @property
    def nombre(self) -> str:
        return self._nombre

    @property
    def huerto(self) -> str:
        return self._nombre


def hashear(password: str) -> str:
    sal = os.urandom(16)
    resumen = hashlib.pbkdf2_hmac("sha256", password.encode(), sal, 100_000)
    return sal.hex() + "$" + resumen.hex()


def verificar(password: str, guardado: str) -> bool:
    try:
        sal_hex, resumen_hex = guardado.split("$")
        resumen = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(sal_hex), 100_000
        )
    except (ValueError, TypeError, AttributeError):
        return False
    return hmac.compare_digest(resumen.hex(), resumen_hex)


class ServicioAuth:
    NOMBRE_VALIDO = re.compile(r"^[a-z0-9_]{3,20}$")
    MIN_PASSWORD = 6

    def __init__(self):
        self._repo = Repositorio.instancia()

    def obtener_usuario(self, nombre: str):
        fila = self._repo.obtener_usuario(nombre)
        return Usuario(fila["nombre"]) if fila else None

    def autenticar(self, nombre: str, password: str) -> Usuario:
        fila = self._repo.obtener_usuario((nombre or "").strip().lower())
        if fila is None or not verificar(password or "", fila["hash"]):
            raise CredencialesInvalidasError("Usuario o contraseña incorrectos")
        return Usuario(fila["nombre"])

    def registrar(self, nombre: str, password: str) -> Usuario:
        nombre = (nombre or "").strip().lower()
        if not self.NOMBRE_VALIDO.fullmatch(nombre):
            raise RegistroInvalidoError(
                "El usuario debe tener de 3 a 20 caracteres: letras, números o guion bajo")
        if len(password or "") < self.MIN_PASSWORD:
            raise RegistroInvalidoError(
                f"La contraseña debe tener al menos {self.MIN_PASSWORD} caracteres")
        self._repo.crear_usuario(nombre, hashear(password))
        self._repo.registrar_evento(nombre, "Registro", "Cuenta nueva y huerto vacío")
        return Usuario(nombre)
