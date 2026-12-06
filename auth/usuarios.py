"""Usuarios, roles y autenticación.

Usuario es la clase base y cada rol la especializa (herencia). Cada rol
define sus permisos de forma distinta (polimorfismo) y el resto del sistema
solo pregunta usuario.puede("accion") sin saber qué rol es.
"""
import hashlib
import hmac
import os
import re
from abc import ABC, abstractmethod

from core.excepciones import (CredencialesInvalidasError, PermisoDenegadoError,
                              RegistroInvalidoError)
from db.repositorio import Repositorio

VER = "ver"
RECONOCER_ALARMA = "reconocer_alarma"
FORZAR_RIEGO = "forzar_riego"
CONFIGURAR = "configurar"
SIMULAR = "simular"


class Usuario(ABC):
    ROL = ""

    def __init__(self, nombre: str, huerto: str = None):
        self._nombre = nombre
        # Huerto cuyas zonas ve y gestiona (por defecto, el suyo propio)
        self._huerto = huerto or nombre

    @property
    def huerto(self) -> str:
        return self._huerto

    @property
    def nombre(self) -> str:
        return self._nombre

    @property
    def rol(self) -> str:
        return self.ROL

    @abstractmethod
    def permisos(self) -> frozenset:
        """Conjunto de acciones que este rol puede realizar."""

    def puede(self, accion: str) -> bool:
        return accion in self.permisos()

    def exigir(self, accion: str) -> None:
        """Lanza PermisoDenegadoError si el rol no permite la acción."""
        if not self.puede(accion):
            raise PermisoDenegadoError(
                f"El rol {self.ROL} no puede realizar la acción '{accion}'"
            )


class Administrador(Usuario):
    ROL = "Administrador"

    def permisos(self) -> frozenset:
        return frozenset({VER, RECONOCER_ALARMA, FORZAR_RIEGO, CONFIGURAR, SIMULAR})


class Operario(Usuario):
    ROL = "Operario"

    def permisos(self) -> frozenset:
        return frozenset({VER, RECONOCER_ALARMA, FORZAR_RIEGO})


class Visitante(Usuario):
    ROL = "Visitante"

    def permisos(self) -> frozenset:
        return frozenset({VER})


ROLES = {clase.ROL: clase for clase in (Administrador, Operario, Visitante)}


def crear_usuario(nombre: str, rol: str, huerto: str = None) -> Usuario:
    """Factoría: construye la subclase adecuada a partir del nombre del rol."""
    try:
        return ROLES[rol](nombre, huerto)
    except KeyError:
        raise ValueError(f"Rol desconocido: {rol}")


# --- Contraseñas: nunca se guardan en texto plano ---
def hashear(password: str) -> str:
    sal = os.urandom(16)
    resumen = hashlib.pbkdf2_hmac("sha256", password.encode(), sal, 100_000)
    return sal.hex() + "$" + resumen.hex()


def verificar(password: str, guardado: str) -> bool:
    sal_hex, resumen_hex = guardado.split("$")
    resumen = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(sal_hex), 100_000
    )
    return hmac.compare_digest(resumen.hex(), resumen_hex)


class ServicioAuth:
    # (usuario, contraseña, rol, huerto). Operario y visitante trabajan en el huerto del admin.
    USUARIOS_DEFECTO = (
        ("admin", "admin123", "Administrador", "admin"),
        ("operario", "operario123", "Operario", "admin"),
        ("visitante", "visitante123", "Visitante", "admin"),
    )
    NOMBRE_VALIDO = re.compile(r"^[a-z0-9_]{3,20}$")
    MIN_PASSWORD = 6

    def __init__(self):
        self._repo = Repositorio.instancia()

    def sembrar_usuarios(self) -> None:
        """Crea las cuentas de prueba si la base de datos está vacía."""
        if self._repo.contar_usuarios() == 0:
            for nombre, password, rol, huerto in self.USUARIOS_DEFECTO:
                self._repo.crear_usuario(nombre, hashear(password), rol, huerto)

    def autenticar(self, nombre: str, password: str) -> Usuario:
        fila = self._repo.obtener_usuario(nombre.strip().lower())
        if fila is None or not verificar(password, fila["hash"]):
            raise CredencialesInvalidasError("Usuario o contraseña incorrectos")
        return crear_usuario(fila["nombre"], fila["rol"], fila["huerto"])

    def registrar(self, nombre: str, password: str) -> Usuario:
        """Crea una cuenta nueva: su dueño administra su propio huerto (vacío al principio)."""
        nombre = (nombre or "").strip().lower()
        if not self.NOMBRE_VALIDO.match(nombre):
            raise RegistroInvalidoError(
                "El usuario debe tener de 3 a 20 caracteres: letras, números o guion bajo")
        if len(password or "") < self.MIN_PASSWORD:
            raise RegistroInvalidoError(
                f"La contraseña debe tener al menos {self.MIN_PASSWORD} caracteres")
        if self._repo.obtener_usuario(nombre) is not None:
            raise RegistroInvalidoError("Ese nombre de usuario ya está en uso")
        self._repo.crear_usuario(nombre, hashear(password), Administrador.ROL, nombre)
        self._repo.registrar_evento(nombre, "Registro", "Cuenta nueva y huerto vacío")
        return crear_usuario(nombre, Administrador.ROL, nombre)