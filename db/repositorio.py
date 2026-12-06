"""Acceso a SQLite.

Repositorio es un Singleton: toda la aplicación comparte una única instancia
y una única conexión. Como varios hilos escriben a la vez, cada operación se
protege con un Lock para evitar condiciones de carrera.
"""
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from core.excepciones import BaseDatosError

RUTA_DEFECTO = Path(__file__).resolve().parent.parent / "data" / "invernadero.db"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT UNIQUE NOT NULL,
    hash TEXT NOT NULL,
    rol TEXT NOT NULL,
    huerto TEXT
);
CREATE TABLE IF NOT EXISTS zonas (
    id TEXT PRIMARY KEY,
    huerto TEXT NOT NULL,
    nombre TEXT NOT NULL,
    cultivo TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lecturas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    zona_id TEXT NOT NULL,
    variable TEXT NOT NULL,
    valor REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_lecturas ON lecturas(zona_id, variable, id);
CREATE TABLE IF NOT EXISTS alarmas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    zona_id TEXT NOT NULL,
    descripcion TEXT NOT NULL,
    estado TEXT NOT NULL,
    reconocida_por TEXT,
    ts_reconocida TEXT,
    ts_resuelta TEXT
);
CREATE TABLE IF NOT EXISTS configuracion (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS eventos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    usuario TEXT NOT NULL,
    accion TEXT NOT NULL,
    detalle TEXT
);
"""


def ahora() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Repositorio:
    _instancia = None
    _candado_clase = threading.Lock()

    @classmethod
    def instancia(cls, ruta=None):
        """Devuelve la única instancia (la crea la primera vez)."""
        with cls._candado_clase:
            if cls._instancia is None:
                cls._instancia = cls(ruta or RUTA_DEFECTO)
            return cls._instancia

    @classmethod
    def reiniciar(cls):
        """Cierra y olvida la instancia (útil para pruebas)."""
        with cls._candado_clase:
            if cls._instancia is not None:
                cls._instancia._conexion.close()
            cls._instancia = None

    def __init__(self, ruta):
        self._candado = threading.Lock()
        if str(ruta) != ":memory:":
            Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conexion = sqlite3.connect(str(ruta), check_same_thread=False)
            self._conexion.row_factory = sqlite3.Row
            self._conexion.executescript(ESQUEMA)
            self._migrar()
        except sqlite3.Error as e:
            raise BaseDatosError(f"No se pudo abrir la base de datos: {e}") from e

    def _migrar(self):
        """Bases de datos antiguas: añade la columna 'huerto' a los usuarios."""
        columnas = [f["name"] for f in self._conexion.execute("PRAGMA table_info(usuarios)")]
        if "huerto" not in columnas:
            with self._conexion:
                self._conexion.execute("ALTER TABLE usuarios ADD COLUMN huerto TEXT")

    # --- Utilidades internas ---
    def _ejecutar(self, sql, params=()):
        try:
            with self._candado, self._conexion:
                cursor = self._conexion.execute(sql, params)
                return cursor.lastrowid
        except sqlite3.Error as e:
            raise BaseDatosError(f"Error de base de datos: {e}") from e

    def _consultar(self, sql, params=()):
        try:
            with self._candado:
                return [dict(f) for f in self._conexion.execute(sql, params).fetchall()]
        except sqlite3.Error as e:
            raise BaseDatosError(f"Error de base de datos: {e}") from e

    # --- Usuarios ---
    def crear_usuario(self, nombre, hash_, rol, huerto=None):
        return self._ejecutar(
            "INSERT INTO usuarios (nombre, hash, rol, huerto) VALUES (?, ?, ?, ?)",
            (nombre, hash_, rol, huerto or nombre),
        )

    def obtener_usuario(self, nombre):
        filas = self._consultar("SELECT * FROM usuarios WHERE nombre = ?", (nombre,))
        return filas[0] if filas else None

    def contar_usuarios(self):
        return self._consultar("SELECT COUNT(*) AS n FROM usuarios")[0]["n"]

    # --- Zonas de cada huerto ---
    def crear_zona(self, id_zona, huerto, nombre, cultivo):
        self._ejecutar(
            "INSERT INTO zonas (id, huerto, nombre, cultivo) VALUES (?, ?, ?, ?)",
            (id_zona, huerto, nombre, cultivo),
        )

    def listar_zonas(self):
        return self._consultar("SELECT * FROM zonas ORDER BY rowid")

    def siguiente_id_zona(self):
        """Identificador libre: z1, z2, z3... (el mayor existente + 1)."""
        numeros = [int(f["id"][1:]) for f in self._consultar("SELECT id FROM zonas")
                   if f["id"][1:].isdigit()]
        return f"z{max(numeros, default=0) + 1}"

    def borrar_zona(self, id_zona):
        """Elimina la zona y todos sus datos (lecturas, alarmas y posición en el plano)."""
        for sql in ("DELETE FROM lecturas WHERE zona_id = ?",
                    "DELETE FROM alarmas WHERE zona_id = ?",
                    "DELETE FROM configuracion WHERE clave = 'pos_' || ?",
                    "DELETE FROM zonas WHERE id = ?"):
            self._ejecutar(sql, (id_zona,))

    # --- Lecturas ---
    def guardar_lectura(self, zona_id, variable, valor):
        self._ejecutar(
            "INSERT INTO lecturas (ts, zona_id, variable, valor) VALUES (?, ?, ?, ?)",
            (ahora(), zona_id, variable, valor),
        )

    def ultimas_lecturas(self, zona_id, variable, n=60):
        """Las n últimas lecturas, de la más antigua a la más reciente."""
        filas = self._consultar(
            "SELECT ts, valor FROM lecturas WHERE zona_id = ? AND variable = ? "
            "ORDER BY id DESC LIMIT ?",
            (zona_id, variable, n),
        )
        return list(reversed(filas))

    # --- Alarmas ---
    def crear_alarma(self, zona_id, descripcion, estado):
        return self._ejecutar(
            "INSERT INTO alarmas (ts, zona_id, descripcion, estado) VALUES (?, ?, ?, ?)",
            (ahora(), zona_id, descripcion, estado),
        )

    def actualizar_alarma(self, alarma_id, estado, reconocida_por=None):
        if estado == "Reconocida":
            self._ejecutar(
                "UPDATE alarmas SET estado = ?, reconocida_por = ?, ts_reconocida = ? "
                "WHERE id = ?",
                (estado, reconocida_por, ahora(), alarma_id),
            )
        elif estado == "Resuelta":
            fecha = ahora()
            fecha_reconocida = fecha if reconocida_por else None
            self._ejecutar(
                "UPDATE alarmas SET estado = ?, ts_resuelta = ?, "
                "reconocida_por = COALESCE(reconocida_por, ?), "
                "ts_reconocida = COALESCE(ts_reconocida, ?) WHERE id = ?",
                (estado, fecha, reconocida_por, fecha_reconocida, alarma_id),
            )
        else:
            self._ejecutar("UPDATE alarmas SET estado = ? WHERE id = ?", (estado, alarma_id))

    def listar_alarmas(self, solo_abiertas=False, limite=100, zonas=None):
        """Alarmas más recientes; 'zonas' limita a las de un conjunto de zonas."""
        condiciones, params = [], []
        if solo_abiertas:
            condiciones.append("estado != 'Resuelta'")
        if zonas is not None:
            zonas = list(zonas)
            if not zonas:
                return []
            condiciones.append(f"zona_id IN ({','.join('?' * len(zonas))})")
            params += zonas
        sql = "SELECT * FROM alarmas"
        if condiciones:
            sql += " WHERE " + " AND ".join(condiciones)
        sql += " ORDER BY id DESC LIMIT ?"
        return self._consultar(sql, (*params, limite))

    def cerrar_alarmas_abiertas(self):
        """Al arrancar, cierra las alarmas que quedaron abiertas de otra ejecución."""
        self._ejecutar(
            "UPDATE alarmas SET estado = 'Resuelta', ts_resuelta = ? "
            "WHERE estado != 'Resuelta'",
            (ahora(),),
        )

    # --- Configuración (p. ej. el horario de iluminación) ---
    def obtener_config(self, clave, defecto=None):
        filas = self._consultar("SELECT valor FROM configuracion WHERE clave = ?", (clave,))
        return filas[0]["valor"] if filas else defecto

    def guardar_config(self, clave, valor):
        self._ejecutar(
            "INSERT INTO configuracion (clave, valor) VALUES (?, ?) "
            "ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor",
            (clave, str(valor)),
        )

    def borrar_config(self, prefijo):
        self._ejecutar("DELETE FROM configuracion WHERE clave LIKE ?", (prefijo + "%",))

    def listar_config(self, prefijo):
        filas = self._consultar(
            "SELECT clave, valor FROM configuracion WHERE clave LIKE ?", (prefijo + "%",))
        return {f["clave"]: f["valor"] for f in filas}

    # --- Historial de acciones ---
    def registrar_evento(self, usuario, accion, detalle=""):
        self._ejecutar(
            "INSERT INTO eventos (ts, usuario, accion, detalle) VALUES (?, ?, ?, ?)",
            (ahora(), usuario, accion, detalle),
        )

    def listar_eventos(self, limite=100):
        return self._consultar("SELECT * FROM eventos ORDER BY id DESC LIMIT ?", (limite,))