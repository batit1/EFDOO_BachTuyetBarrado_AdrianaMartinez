import unittest

from auth.usuarios import (RECONOCER_ALARMA, SIMULAR, Administrador, Operario, ServicioAuth,
                           Usuario, Visitante, crear_usuario, hashear, verificar)
from core import eventos
from core.alarma import GestorAlarmas
from core.cultivo import PerfilCultivo
from core.excepciones import (CredencialesInvalidasError, PermisoDenegadoError,
                              TransicionAlarmaError)
from core.invernadero import ConstructorZona
from tests.base import ConBaseDatos


class TestUsuarios(ConBaseDatos):
    def test_usuario_es_abstracto(self):
        with self.assertRaises(TypeError):
            Usuario("x")

    def test_permisos_distintos_por_rol(self):
        self.assertTrue(Administrador("a").puede(SIMULAR))
        self.assertTrue(Operario("o").puede(RECONOCER_ALARMA))
        self.assertFalse(Operario("o").puede(SIMULAR))
        self.assertFalse(Visitante("v").puede(RECONOCER_ALARMA))

    def test_exigir_lanza_excepcion(self):
        with self.assertRaises(PermisoDenegadoError):
            Visitante("v").exigir(RECONOCER_ALARMA)

    def test_factoria(self):
        self.assertIsInstance(crear_usuario("o", "Operario"), Operario)
        with self.assertRaises(ValueError):
            crear_usuario("x", "Rey")

    def test_contrasena_con_hash_y_sal(self):
        guardado = hashear("secreto")
        self.assertNotIn("secreto", guardado)
        self.assertTrue(verificar("secreto", guardado))
        self.assertFalse(verificar("otra", guardado))
        self.assertNotEqual(hashear("secreto"), guardado)  # sal distinta

    def test_autenticacion(self):
        servicio = ServicioAuth()
        servicio.sembrar_usuarios()
        self.assertIsInstance(servicio.autenticar("admin", "admin123"), Administrador)
        with self.assertRaises(CredencialesInvalidasError):
            servicio.autenticar("admin", "mal")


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

    def test_espera_feedback_aunque_la_condicion_termine(self):
        self.evaluar(15)
        self.evaluar(0)  # vuelve a la normalidad
        self.assertEqual(self.nuevas[0].estado, "Activa")  # sigue esperando al usuario

    def test_ciclo_activa_reconocida_resuelta(self):
        self.evaluar(15)
        alarma = self.nuevas[0]
        self.gestor.reconocer(alarma.id, Operario("op"))
        self.assertEqual(alarma.estado, "Reconocida")
        self.evaluar(0)
        self.assertEqual(alarma.estado, "Resuelta")

    def test_visitante_no_puede_reconocer(self):
        self.evaluar(15)
        with self.assertRaises(PermisoDenegadoError):
            self.gestor.reconocer(self.nuevas[0].id, Visitante("v"))

    def test_reconocer_dos_veces_falla(self):
        self.evaluar(15)
        self.gestor.reconocer(self.nuevas[0].id, Operario("op"))
        with self.assertRaises(TransicionAlarmaError):
            self.gestor.reconocer(self.nuevas[0].id, Operario("op"))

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
