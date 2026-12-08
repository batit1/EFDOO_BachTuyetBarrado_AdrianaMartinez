"""Acceso a SQLite.

Repositorio es un Singleton: toda la aplicación comparte una única instancia
y una única conexión. Como varios hilos escriben a la vez, cada operación se
protege con un Lock para evitar condiciones de carrera.
"""
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from core.excepciones import BaseDatosError, RegistroInvalidoError

RUTA_DEFECTO = Path(__file__).resolve().parent.parent / "data" / "invernadero.db"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT UNIQUE NOT NULL,
    hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS nombres_retirados (nombre TEXT PRIMARY KEY);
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
CREATE INDEX IF NOT EXISTS idx_lecturas_fecha ON lecturas(zona_id, variable, ts);
CREATE TABLE IF NOT EXISTS alarmas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    zona_id TEXT NOT NULL,
    descripcion TEXT NOT NULL,
    estado TEXT NOT NULL,
    severidad TEXT NOT NULL DEFAULT 'AVISO',
    tipo TEXT NOT NULL DEFAULT 'UMBRAL',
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
CREATE INDEX IF NOT EXISTS idx_eventos_usuario_fecha ON eventos(usuario, ts);
CREATE TABLE IF NOT EXISTS modos_actuadores (
    actuador_id TEXT PRIMARY KEY,
    zona_id TEXT NOT NULL,
    modo TEXT NOT NULL,
    encendido INTEGER NOT NULL,
    caduca TEXT,
    usuario TEXT NOT NULL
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
            if hasattr(self, "_conexion"):
                self._conexion.close()
            raise BaseDatosError(f"No se pudo abrir la base de datos: {e}") from e
        except Exception:
            self._conexion.close()
            raise

    def _migrar(self):
        """Retira el modelo anterior en una transacción, sin borrar datos de cultivo.

        Solo las cuentas que conservan las credenciales públicas originales se
        retiran. Sus nombres quedan reservados para impedir apropiarse de datos.
        Las cuentas con contraseña cambiada se conservan. El propietario siempre
        es el nombre de usuario; las antiguas asignaciones compartidas se ignoran.
        """
        columnas = [f["name"] for f in self._conexion.execute("PRAGMA table_info(usuarios)")]
        if "rol" in columnas or "huerto" in columnas:
            from auth.usuarios import verificar
            with self._conexion:
                self._conexion.execute("BEGIN")
                self._conexion.execute("CREATE TABLE usuarios_nuevos ("
                                       "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                                       "nombre TEXT UNIQUE NOT NULL, hash TEXT NOT NULL)")
                for fila in self._conexion.execute("SELECT id, nombre, hash FROM usuarios").fetchall():
                    nombre = fila["nombre"]
                    retirada = (nombre in ("admin", "operario", "visitante")
                                and verificar(nombre + "123", fila["hash"]))
                    if retirada:
                        self._conexion.execute("INSERT OR IGNORE INTO nombres_retirados VALUES (?)", (nombre,))
                    else:
                        self._conexion.execute("INSERT INTO usuarios_nuevos VALUES (?, ?, ?)", tuple(fila))
                self._conexion.execute("DROP TABLE usuarios")
                self._conexion.execute("ALTER TABLE usuarios_nuevos RENAME TO usuarios")
                self._conexion.execute("DELETE FROM configuracion WHERE clave = 'demo_sembrada'")
        columnas_alarmas = {f["name"] for f in self._conexion.execute("PRAGMA table_info(alarmas)")}
        with self._conexion:
            self._conexion.execute("BEGIN")
            for columna, defecto in (("severidad", "AVISO"), ("tipo", "UMBRAL")):
                if columna not in columnas_alarmas:
                    self._conexion.execute(f"ALTER TABLE alarmas ADD COLUMN {columna} TEXT NOT NULL DEFAULT '{defecto}'")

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
    def crear_usuario(self, nombre, hash_):
        try:
            with self._candado, self._conexion:
                if self._conexion.execute("SELECT 1 FROM usuarios WHERE nombre = ?", (nombre,)).fetchone():
                    raise RegistroInvalidoError("Ese nombre de usuario ya está en uso")
                reservado = self._conexion.execute(
                    "SELECT nombre FROM nombres_retirados WHERE nombre = ? "
                    "UNION SELECT huerto FROM zonas WHERE huerto = ?", (nombre, nombre)).fetchone()
                if reservado:
                    raise RegistroInvalidoError("Ese nombre de usuario no está disponible")
                return self._conexion.execute(
                    "INSERT INTO usuarios (nombre, hash) VALUES (?, ?)", (nombre, hash_)).lastrowid
        except sqlite3.IntegrityError as e:
            raise RegistroInvalidoError("Ese nombre de usuario ya está en uso") from e
        except sqlite3.Error as e:
            raise BaseDatosError(f"Error de base de datos: {e}") from e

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
                    "DELETE FROM modos_actuadores WHERE zona_id = ?",
                    "DELETE FROM configuracion WHERE clave = 'pos_' || ?",
                    "DELETE FROM zonas WHERE id = ?"):
            self._ejecutar(sql, (id_zona,))

    # --- Lecturas ---
    def guardar_lectura(self, zona_id, variable, valor, ts=None):
        self._ejecutar(
            "INSERT INTO lecturas (ts, zona_id, variable, valor) VALUES (?, ?, ?, ?)",
            (ts or ahora(), zona_id, variable, valor),
        )

    def ultimas_lecturas(self, zona_id, variable, n=60):
        """Las n últimas lecturas, de la más antigua a la más reciente."""
        filas = self._consultar(
            "SELECT ts, valor FROM lecturas WHERE zona_id = ? AND variable = ? "
            "ORDER BY id DESC LIMIT ?",
            (zona_id, variable, n),
        )
        return list(reversed(filas))

    def lecturas_periodo(self, zona_id, variable, desde, hasta, intervalo_s=None):
        """Serie cronológica exacta o agrupada por intervalo para dibujar sin saturar el navegador."""
        if intervalo_s is None:
            return self._consultar(
                "SELECT ts, valor FROM lecturas WHERE zona_id=? AND variable=? AND ts>=? AND ts<=? "
                "ORDER BY ts, id", (zona_id, variable, desde, hasta))
        return self._consultar(
            "SELECT MAX(ts) AS ts, AVG(valor) AS valor FROM lecturas "
            "WHERE zona_id=? AND variable=? AND ts>=? AND ts<=? "
            "GROUP BY CAST(strftime('%s', ts) / ? AS INTEGER) ORDER BY ts",
            (zona_id, variable, desde, hasta, intervalo_s))

    def estadistica_lecturas(self, zona_id, variable, desde, hasta, minimo, maximo,
                             hora_inicio=None, hora_fin=None):
        condiciones = ["zona_id=?", "variable=?", "ts>=?", "ts<=?"]
        parametros = [zona_id, variable, desde, hasta]
        if hora_inicio is not None and hora_fin is not None:
            operador = "AND" if hora_inicio < hora_fin else "OR"
            condiciones.append(f"(strftime('%H:%M', ts)>=? {operador} strftime('%H:%M', ts)<?)")
            parametros.extend((hora_inicio, hora_fin))
        fila = self._consultar(
            "SELECT COUNT(*) AS total, COALESCE(SUM(CASE WHEN valor BETWEEN ? AND ? "
            "THEN 1 ELSE 0 END), 0) AS buenas FROM lecturas WHERE " + " AND ".join(condiciones),
            (minimo, maximo, *parametros))[0]
        return fila

    # --- Alarmas ---
    def crear_alarma(self, zona_id, descripcion, estado, severidad="AVISO", tipo="UMBRAL", ts=None):
        return self._ejecutar(
            "INSERT INTO alarmas (ts, zona_id, descripcion, estado, severidad, tipo) VALUES (?, ?, ?, ?, ?, ?)",
            (ts or ahora(), zona_id, descripcion, estado, severidad, tipo),
        )

    def actualizar_alarma(self, alarma_id, estado, reconocida_por=None, ts=None):
        if estado == "Reconocida":
            self._ejecutar(
                "UPDATE alarmas SET estado = ?, reconocida_por = ?, ts_reconocida = ? "
                "WHERE id = ?",
                (estado, reconocida_por, ts or ahora(), alarma_id),
            )
        elif estado == "Resuelta":
            fecha = ts or ahora()
            self._ejecutar(
                "UPDATE alarmas SET estado = ?, ts_resuelta = ? WHERE id = ?",
                (estado, fecha, alarma_id),
            )
        else:
            self._ejecutar("UPDATE alarmas SET estado = ? WHERE id = ?", (estado, alarma_id))

    def escalar_alarma(self, alarma_id):
        self._ejecutar("UPDATE alarmas SET severidad = 'CRITICA' WHERE id = ? AND estado = 'Activa'",
                       (alarma_id,))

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

    def borrar_config(self, clave):
        self._ejecutar("DELETE FROM configuracion WHERE clave = ?", (clave,))

    def listar_config(self, prefijo):
        filas = self._consultar(
            "SELECT clave, valor FROM configuracion WHERE clave LIKE ?", (prefijo + "%",))
        return {f["clave"]: f["valor"] for f in filas}

    # --- Historial de acciones ---
    def registrar_evento(self, usuario, accion, detalle="", ts=None):
        self._ejecutar(
            "INSERT INTO eventos (ts, usuario, accion, detalle) VALUES (?, ?, ?, ?)",
            (ts or ahora(), usuario, accion, detalle),
        )

    def listar_eventos(self, usuario, limite=100):
        return self._consultar("SELECT * FROM eventos WHERE usuario = ? ORDER BY id DESC LIMIT ?",
                               (usuario, limite))

    def acciones_eventos(self, usuario):
        return [fila["accion"] for fila in self._consultar(
            "SELECT DISTINCT accion FROM eventos WHERE usuario=? ORDER BY accion", (usuario,))]

    def eventos_filtrados(self, usuario, accion=None, desde=None, hasta=None,
                         limite=20, desplazamiento=0):
        condiciones, parametros = ["usuario=?"], [usuario]
        if accion:
            condiciones.append("accion=?")
            parametros.append(accion)
        if desde:
            condiciones.append("ts>=?")
            parametros.append(desde)
        if hasta:
            condiciones.append("ts<?")
            parametros.append(hasta)
        donde = " WHERE " + " AND ".join(condiciones)
        total = self._consultar("SELECT COUNT(*) AS n FROM eventos" + donde, parametros)[0]["n"]
        sql = "SELECT * FROM eventos" + donde + " ORDER BY id DESC"
        if limite is not None:
            sql += " LIMIT ? OFFSET ?"
            parametros.extend((limite, desplazamiento))
        return total, self._consultar(sql, parametros)

    def modos_actuadores(self, zona_id):
        return self._consultar("SELECT * FROM modos_actuadores WHERE zona_id = ?", (zona_id,))

    def guardar_modo(self, actuador_id, zona_id, modo, encendido, caduca, usuario, ts=None):
        """El control y su auditoría se confirman juntos."""
        try:
            with self._candado, self._conexion:
                self._conexion.execute(
                    "INSERT INTO modos_actuadores VALUES (?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(actuador_id) DO UPDATE SET modo=excluded.modo, encendido=excluded.encendido, "
                    "caduca=excluded.caduca, usuario=excluded.usuario",
                    (actuador_id, zona_id, modo, int(encendido), caduca, usuario))
                self._conexion.execute("INSERT INTO eventos (ts,usuario,accion,detalle) VALUES (?, ?, ?, ?)",
                    (ts or ahora(), usuario, "Modo de actuador",
                     f"{zona_id}/{actuador_id}: {modo}, encendido={encendido}, caduca={caduca or '—'}"))
        except sqlite3.Error as error:
            raise BaseDatosError(f"No se pudo guardar el modo: {error}") from error
