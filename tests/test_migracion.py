"""Migración real de archivos SQLite de las dos versiones anteriores."""
from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from auth.usuarios import hashear
from core.excepciones import CredencialesInvalidasError, RegistroInvalidoError
from core.invernadero import Invernadero
from db.repositorio import ESQUEMA, Repositorio


class TestMigracion(unittest.TestCase):
    def setUp(self):
        Repositorio.reiniciar()
        self.temporal = tempfile.TemporaryDirectory()
        self.ruta = Path(self.temporal.name) / "anterior.db"
        self.hash_ana = hashear("secreto1")

    def tearDown(self):
        Repositorio.reiniciar()
        self.temporal.cleanup()

    def preparar(self, con_huerto=True):
        with closing(sqlite3.connect(self.ruta)) as db, db:
            db.executescript(ESQUEMA)
            db.execute("DROP TABLE usuarios")
            db.execute("CREATE TABLE usuarios (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                       "nombre TEXT UNIQUE NOT NULL, hash TEXT NOT NULL, rol TEXT NOT NULL"
                       + (", huerto TEXT" if con_huerto else "") + ")")
            for nombre, hash_, rol in (("ana", self.hash_ana, "Administrador"),
                                      ("luis", hashear("secreto2"), "Visitante"),
                                      ("admin", hashear("admin123"), "Administrador"),
                                      ("operario", hashear("operario123"), "Operario"),
                                      ("visitante", hashear("visitante123"), "Visitante")):
                valores = (nombre, hash_, rol) + (("ana" if nombre == "luis" else nombre,) if con_huerto else ())
                db.execute("INSERT INTO usuarios (nombre, hash, rol" + (", huerto" if con_huerto else "")
                           + ") VALUES (" + ",".join("?" for _ in valores) + ")", valores)
            db.execute("INSERT INTO zonas VALUES ('z1', 'ana', 'Tomates', 'Tomate')")
            db.execute("INSERT INTO zonas VALUES ('z2', 'admin', 'Cultivo anterior', 'Fresa')")
            db.execute("INSERT INTO lecturas (ts,zona_id,variable,valor) VALUES ('2026-01-01','z1','luz',1234)")
            db.execute("INSERT INTO alarmas (ts,zona_id,descripcion,estado) VALUES ('2026-01-01','z1','Luz baja','Resuelta')")
            db.executemany("INSERT INTO configuracion VALUES (?, ?)",
                           [("luz_inicio:ana", "08:00"), ("riego_horas:ana", "09:30"),
                            ("pos_z1", "100,50"), ("demo_sembrada", "1")])
            db.execute("INSERT INTO eventos (ts,usuario,accion) VALUES ('2026-01-01','ana','Añadir zona')")

    def comprobar_migracion(self):
        inv = Invernadero(ruta_bd=self.ruta)
        try:
            ana = inv.autenticar("ANA", "secreto1")
            luis = inv.autenticar("luis", "secreto2")
            self.assertEqual(inv.instantanea(luis), [])  # ya no comparte el huerto de Ana
            self.assertEqual(inv.instantanea(ana)[0]["id"], "z1")
            self.assertEqual(inv.lecturas(ana, "z1", "luz")[0]["valor"], 1234)
            self.assertEqual(len(inv.alarmas(ana)), 1)
            self.assertEqual(inv.horario_iluminacion(ana)["inicio"], "08:00")
            self.assertEqual(inv.programa_riego(ana)["horas"], "09:30")
            self.assertEqual(inv.posiciones_zonas(ana), {"z1": (100, 50)})
            self.assertEqual(len(inv.eventos(ana)), 1)
            self.assertEqual(inv.eventos(luis), [])
            self.assertEqual(Repositorio.instancia().obtener_usuario("ana")["hash"], self.hash_ana)
            for nombre in ("admin", "operario", "visitante"):
                self.assertIsNone(inv.recuperar_usuario(nombre))
                with self.assertRaises(CredencialesInvalidasError):
                    inv.autenticar(nombre, nombre + "123")
                with self.assertRaises(RegistroInvalidoError):
                    inv.registrar(nombre, "otra-clave")
            # Los datos anteriores no se eliminan ni se entregan a una cuenta nueva.
            self.assertEqual(len(Repositorio.instancia().listar_zonas()), 2)
            self.assertEqual(Repositorio.instancia().contar_usuarios(), 2)
            inv.anadir_zona(luis, "Propia", "Fresa")
        finally:
            inv.detener()
        with closing(sqlite3.connect(self.ruta)) as db, db:
            self.assertEqual([f[1] for f in db.execute("PRAGMA table_info(usuarios)")], ["id", "nombre", "hash"])
        Repositorio.reiniciar()
        otro = Invernadero(ruta_bd=self.ruta)
        try:
            self.assertEqual(len(otro.instantanea(otro.autenticar("luis", "secreto2"))), 1)
            self.assertEqual(Repositorio.instancia().contar_usuarios(), 2)
        finally:
            otro.detener()

    def test_base_con_huertos_compartidos(self):
        self.preparar()
        self.comprobar_migracion()

    def test_base_antigua_sin_columna_huerto(self):
        self.preparar(con_huerto=False)
        self.comprobar_migracion()

    def test_conserva_cuenta_si_cambio_la_contrasena_original(self):
        self.preparar()
        nuevo_hash = hashear("clave-personal")
        with closing(sqlite3.connect(self.ruta)) as db, db:
            db.execute("UPDATE usuarios SET hash = ? WHERE nombre = 'admin'", (nuevo_hash,))
        inv = Invernadero(ruta_bd=self.ruta)
        try:
            usuario = inv.autenticar("admin", "clave-personal")
            self.assertEqual(inv.instantanea(usuario)[0]["id"], "z2")
            with self.assertRaises(CredencialesInvalidasError):
                inv.autenticar("admin", "admin123")
        finally:
            inv.detener()

    def test_fallo_revierte_la_migracion_entera(self):
        self.preparar()
        with patch("auth.usuarios.verificar", side_effect=[True, RuntimeError("fallo")]):
            with self.assertRaises(RuntimeError):
                Repositorio(self.ruta)
        with closing(sqlite3.connect(self.ruta)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0], 5)
            self.assertIn("rol", [f[1] for f in db.execute("PRAGMA table_info(usuarios)")])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM nombres_retirados").fetchone()[0], 0)
            self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='usuarios_nuevos'").fetchone())
