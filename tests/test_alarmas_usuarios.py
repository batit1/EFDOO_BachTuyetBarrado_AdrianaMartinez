import unittest

from auth.usuarios import ServicioAuth, Usuario, hashear, verificar
from core import eventos
from core.alarma import GestorAlarmas
from core.cultivo import PerfilCultivo
from core.excepciones import (CredencialesInvalidasError,
                              TransicionAlarmaError)
from core.invernadero import ConstructorZona
from tests.base import ConBaseDatos


class TestUsuarios(ConBaseDatos):
    def test_usuario_solo_tiene_su_huerto(self):
        usuario = Usuario("ana")
        self.assertEqual(usuario.huerto, "ana")
        with self.assertRaises(AttributeError):
            usuario.huerto = "luis"
        with self.assertRaises(TypeError):
            Usuario("ana", "luis")

    def test_contrasena_con_hash_y_sal(self):
        guardado = hashear("secreto")
        self.assertNotIn("secreto", guardado)
        self.assertTrue(verificar("secreto", guardado))
        self.assertFalse(verificar("otra", guardado))
        self.assertNotEqual(hashear("secreto"), guardado)  # sal distinta

    def test_autenticacion(self):
        servicio = ServicioAuth()
        servicio.registrar("ana", "secreto1")
        self.assertIsInstance(servicio.autenticar("ana", "secreto1"), Usuario)
        with self.assertRaises(CredencialesInvalidasError):
            servicio.autenticar("ana", "mal")


class TestAlarmas(ConBaseDatos):
    def setUp(self):
        super().setUp()
        self.bus = eventos.BusEventos()
        self.gestor = GestorAlarmas(self.bus)
        perfil = PerfilCultivo("Test", 18, 28, 60, 80)
        self.zona = (ConstructorZona("z1", "Test").cultivo(perfil)
                     .sensor_temperatura(23).construir())
        self.sensor = self.zona.sensores[0]
        self.nuevas = []
        self.bus.suscribir(eventos.ALARMA_NUEVA, lambda alarma: self.nuevas.append(alarma))

    def evaluar(self, delta):
        self.sensor.forzar(delta)
        self.sensor.leer()
        self.gestor.evaluar(self.zona)

    def test_se_crea_una_alarma_y_se_avisa_por_el_bus(self):
        self.evaluar(15)  # 38 °C
        self.assertEqual(len(self.nuevas), 1)
        self.assertEqual(self.nuevas[0].estado, "Activa")
        self.evaluar(15)  # sigue alta: no se duplica
        self.assertEqual(len(self.nuevas), 1)

    def test_se_resuelve_sin_reconocimiento_al_volver_a_rango(self):
        self.evaluar(15)
        self.evaluar(0)  # vuelve a la normalidad
        self.assertEqual(self.nuevas[0].estado, "Resuelta")
        fila = self.repo.listar_alarmas()[0]
        self.assertEqual(fila["estado"], "Resuelta")
        self.assertIsNotNone(fila["ts_resuelta"])
        self.assertIsNone(fila["reconocida_por"])
        self.assertIsNone(fila["ts_reconocida"])

    def test_ciclo_activa_reconocida_resuelta(self):
        self.evaluar(15)
        alarma = self.nuevas[0]
        self.gestor.reconocer(alarma.id, Usuario("ana"))
        self.assertEqual(alarma.estado, "Reconocida")
        self.evaluar(0)
        self.assertEqual(alarma.estado, "Resuelta")

    def test_reconocer_exige_zona_permitida(self):
        self.evaluar(15)
        with self.assertRaises(TransicionAlarmaError):
            self.gestor.reconocer(self.nuevas[0].id, Usuario("luis"), zonas_permitidas=set())
        self.assertEqual(self.nuevas[0].estado, "Activa")

    def test_reconocer_dos_veces_falla(self):
        self.evaluar(15)
        self.gestor.reconocer(self.nuevas[0].id, Usuario("ana"))
        with self.assertRaises(TransicionAlarmaError):
            self.gestor.reconocer(self.nuevas[0].id, Usuario("ana"))

    def test_las_alarmas_se_guardan_en_sqlite(self):
        self.evaluar(15)
        filas = self.repo.listar_alarmas()
        self.assertEqual(len(filas), 1)
        self.assertEqual(filas[0]["descripcion"], "Temperatura alta")


class TestRepositorio(ConBaseDatos):
    def test_singleton(self):
        from db.repositorio import Repositorio
        self.assertIs(Repositorio.instancia(), Repositorio.instancia())

    def test_lecturas_ordenadas(self):
        for valor in (1.0, 2.0, 3.0):
            self.repo.guardar_lectura("z1", "luz", valor)
        self.assertEqual([f["valor"] for f in self.repo.ultimas_lecturas("z1", "luz", 2)], [2.0, 3.0])

    def test_configuracion(self):
        self.assertEqual(self.repo.obtener_config("x", "defecto"), "defecto")
        self.repo.guardar_config("x", "1")
        self.repo.guardar_config("x", "2")  # actualiza, no duplica
        self.assertEqual(self.repo.obtener_config("x"), "2")


if __name__ == "__main__":
    unittest.main()
