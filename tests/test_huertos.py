import time
import unittest

from auth.usuarios import Administrador, Operario, ServicioAuth, Visitante
from core.actuadores import Iluminacion
from core.cultivo import CATALOGO, obtener_perfil
from core.excepciones import (CredencialesInvalidasError, CultivoDesconocidoError, HuertoError,
                              PermisoDenegadoError, RegistroInvalidoError,
                              ZonaNoEncontradaError)
from core.invernadero import MAX_ZONAS_HUERTO, Invernadero
from tests.base import ConBaseDatos


class TestCatalogo(unittest.TestCase):
    def test_hay_varios_cultivos_con_icono_y_color(self):
        self.assertGreaterEqual(len(CATALOGO), 10)
        for perfil in CATALOGO.values():
            self.assertTrue(perfil.emoji and perfil.color.startswith("#"))

    def test_la_iluminacion_puede_compensar_en_todos_los_cultivos(self):
        for perfil in CATALOGO.values():
            # De noche, con la lámpara sola, la luz debe llegar al mínimo del cultivo
            self.assertLess(perfil.luz_min, Iluminacion.POTENCIA_LUX, perfil.nombre)
            # El margen de apagado supera la potencia de la lámpara: no parpadea
            self.assertGreaterEqual(perfil.margen_luz, Iluminacion.POTENCIA_LUX, perfil.nombre)
            # La luz natural máxima no supera lo que tolera el cultivo
            self.assertLess(perfil.luz_pico, perfil.luz_max, perfil.nombre)

    def test_valores_de_arranque_dentro_del_rango_ideal(self):
        for perfil in CATALOGO.values():
            self.assertTrue(perfil.temp_min < perfil.temp_base < perfil.temp_max)
            self.assertTrue(perfil.hum_min < perfil.hum_base < perfil.hum_max)

    def test_cultivo_desconocido(self):
        with self.assertRaises(CultivoDesconocidoError):
            obtener_perfil("Plátano")


class TestRegistro(ConBaseDatos):
    def setUp(self):
        super().setUp()
        self.auth = ServicioAuth()
        self.auth.sembrar_usuarios()

    def test_registro_crea_administrador_de_su_propio_huerto(self):
        usuario = self.auth.registrar("Laura_9", "secreto1")
        self.assertIsInstance(usuario, Administrador)
        self.assertEqual((usuario.nombre, usuario.huerto), ("laura_9", "laura_9"))

    def test_se_puede_entrar_despues_de_registrarse_sin_importar_mayusculas(self):
        self.auth.registrar("laura", "secreto1")
        self.assertEqual(self.auth.autenticar("LAURA", "secreto1").huerto, "laura")
        with self.assertRaises(CredencialesInvalidasError):
            self.auth.autenticar("laura", "otra-clave")

    def test_datos_invalidos(self):
        for nombre, password in (("ab", "secreto1"), ("con espacios", "secreto1"),
                                 ("laura", "123"), ("", "secreto1"), ("admin", "secreto1")):
            with self.assertRaises(RegistroInvalidoError, msg=nombre):
                self.auth.registrar(nombre, password)

    def test_usuarios_de_prueba_comparten_el_huerto_admin(self):
        self.assertEqual(self.auth.autenticar("operario", "operario123").huerto, "admin")
        self.assertEqual(self.auth.autenticar("visitante", "visitante123").huerto, "admin")


class TestHuertos(ConBaseDatos):
    def setUp(self):
        super().setUp()
        self.inv = Invernadero(intervalo=0.05)
        self.admin = self.inv.autenticar("admin", "admin123")
        self.ana = self.inv.registrar("ana", "secreto1")
        self.luis = self.inv.registrar("luis", "secreto1")

    def tearDown(self):
        self.inv.detener()
        super().tearDown()

    def test_huerto_demo_para_admin_y_vacio_para_los_nuevos(self):
        self.assertEqual(len(self.inv.instantanea("admin")), 5)
        self.assertEqual(self.inv.instantanea("ana"), [])

    def test_anadir_zona_con_cultivo_elegido(self):
        id_zona = self.inv.anadir_zona(self.ana, "Mis tomates", "Tomate")
        zona = self.inv.instantanea("ana")[0]
        self.assertEqual((zona["id"], zona["nombre"], zona["cultivo"]), (id_zona, "Mis tomates", "Tomate"))
        self.assertEqual(self.inv.anadir_zona(self.ana, "", "Fresa") != id_zona, True)
        self.assertEqual(self.inv.instantanea("ana")[1]["nombre"], "Fresa")  # nombre por defecto

    def test_cada_usuario_solo_ve_y_toca_lo_suyo(self):
        id_ana = self.inv.anadir_zona(self.ana, "Zona de Ana", "Pepino")
        self.assertEqual(self.inv.instantanea("luis"), [])
        with self.assertRaises(ZonaNoEncontradaError):
            self.inv.eliminar_zona(self.luis, id_ana)
        with self.assertRaises(ZonaNoEncontradaError):
            self.inv.forzar_riego(self.luis, id_ana)
        with self.assertRaises(ZonaNoEncontradaError):
            self.inv.lecturas(self.luis, id_ana, "luz")
        with self.assertRaises(ZonaNoEncontradaError):
            self.inv.mover_zona(self.luis, id_ana, 10, 10)
        with self.assertRaises(ZonaNoEncontradaError):
            self.inv.simular(self.luis, id_ana, "temperatura", 5)

    def test_limite_de_zonas_por_huerto(self):
        for i in range(MAX_ZONAS_HUERTO):
            self.inv.anadir_zona(self.ana, f"Zona {i}", "Lechuga")
        with self.assertRaises(HuertoError):
            self.inv.anadir_zona(self.ana, "Una más", "Lechuga")
        self.inv.anadir_zona(self.luis, "Otra persona sí puede", "Lechuga")

    def test_solo_quien_configura_puede_anadir_o_quitar(self):
        operario = Operario("operario", "admin")
        with self.assertRaises(PermisoDenegadoError):
            self.inv.anadir_zona(operario, "Colada", "Tomate")
        with self.assertRaises(PermisoDenegadoError):
            self.inv.eliminar_zona(Visitante("visitante", "admin"), "z1")

    def test_datos_de_zona_invalidos(self):
        with self.assertRaises(CultivoDesconocidoError):
            self.inv.anadir_zona(self.ana, "X", "Plátano")
        with self.assertRaises(HuertoError):
            self.inv.anadir_zona(self.ana, "n" * 40, "Tomate")

    def test_la_zona_nueva_genera_lecturas_y_al_eliminarla_se_borran_sus_datos(self):
        self.inv.iniciar()
        id_zona = self.inv.anadir_zona(self.ana, "Fresas de Ana", "Fresa")  # con la simulación en marcha
        time.sleep(0.6)
        self.assertGreater(len(self.inv.lecturas(self.ana, id_zona, "luz")), 3)
        self.inv.eliminar_zona(self.ana, id_zona)
        time.sleep(0.3)
        self.assertEqual(self.inv.instantanea("ana"), [])
        self.assertEqual(self.repo.ultimas_lecturas(id_zona, "luz"), [])  # sin lecturas huérfanas

    def test_las_zonas_se_conservan_al_reiniciar(self):
        self.inv.anadir_zona(self.ana, "Persistente", "Cebolla")
        self.inv.detener()
        otro = Invernadero(intervalo=0.05)  # como arrancar la aplicación de nuevo
        try:
            self.assertEqual([z["nombre"] for z in otro.instantanea("ana")], ["Persistente"])
            self.assertEqual(len(otro.instantanea("admin")), 5)  # y la demo no se duplica
        finally:
            otro.detener()

    def test_horario_y_riego_son_de_cada_huerto(self):
        self.inv.configurar_horario(self.ana, "08:00", "18:00")
        self.assertEqual(self.inv.horario_iluminacion("ana")["inicio"], "08:00")
        self.assertEqual(self.inv.horario_iluminacion("luis")["inicio"], "06:00")
        self.inv.configurar_riego(self.ana, "09:30", 12)
        self.assertEqual(self.inv.programa_riego("ana")["horas"], "09:30")
        self.assertNotEqual(self.inv.programa_riego("luis")["horas"], "09:30")

    def test_posiciones_solo_de_las_zonas_propias(self):
        id_ana = self.inv.anadir_zona(self.ana, "A", "Tomate")
        self.inv.mover_zona(self.ana, id_ana, 100, 50)
        self.assertEqual(self.inv.posiciones_zonas("ana"), {id_ana: (100.0, 50.0)})
        self.assertEqual(self.inv.posiciones_zonas("luis"), {})
        self.inv.restablecer_posiciones(self.ana)
        self.assertEqual(self.inv.posiciones_zonas("ana"), {})

    def test_las_alarmas_son_de_cada_huerto(self):
        self.inv.iniciar()
        id_ana = self.inv.anadir_zona(self.ana, "Calor", "Tomate")
        self.inv.simular(self.ana, id_ana, "temperatura", 15)  # +15 °C de golpe
        for _ in range(60):
            time.sleep(0.1)
            if self.inv.alarmas("ana"):
                break
        self.assertTrue(self.inv.alarmas("ana"))
        self.assertEqual(self.inv.alarmas("luis"), [])
        with self.assertRaises(Exception):  # Luis no puede reconocer una alarma ajena
            self.inv.reconocer_alarma(self.inv.alarmas("ana")[0]["id"], self.luis)


if __name__ == "__main__":
    unittest.main()
