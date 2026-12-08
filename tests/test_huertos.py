import time
import unittest

from auth.usuarios import ServicioAuth, Usuario
from core.actuadores import Iluminacion
from core.cultivo import CATALOGO, obtener_perfil
from core.excepciones import (CredencialesInvalidasError, CultivoDesconocidoError, HuertoError,
                              TransicionAlarmaError, RegistroInvalidoError,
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

    def test_registro_crea_usuario_de_su_propio_huerto(self):
        usuario = self.auth.registrar("Laura_9", "secreto1")
        self.assertIsInstance(usuario, Usuario)
        self.assertEqual((usuario.nombre, usuario.huerto), ("laura_9", "laura_9"))

    def test_se_puede_entrar_despues_de_registrarse_sin_importar_mayusculas(self):
        self.auth.registrar("laura", "secreto1")
        self.assertEqual(self.auth.autenticar("LAURA", "secreto1").huerto, "laura")
        with self.assertRaises(CredencialesInvalidasError):
            self.auth.autenticar("laura", "otra-clave")

    def test_datos_invalidos(self):
        for nombre, password in (("ab", "secreto1"), ("con espacios", "secreto1"),
                                 ("laura", "123"), ("", "secreto1")):
            with self.assertRaises(RegistroInvalidoError, msg=nombre):
                self.auth.registrar(nombre, password)

    def test_nombre_duplicado_normalizado(self):
        self.auth.registrar("ana", "secreto1")
        with self.assertRaises(RegistroInvalidoError):
            self.auth.registrar(" ANA ", "secreto2")



class TestHuertos(ConBaseDatos):
    def setUp(self):
        super().setUp()
        self.inv = Invernadero(intervalo=0.05)
        self.ana = self.inv.registrar("ana", "secreto1")
        self.luis = self.inv.registrar("luis", "secreto1")

    def tearDown(self):
        self.inv.detener()
        super().tearDown()

    def test_todos_los_huertos_empiezan_vacios(self):
        self.assertEqual(self.inv.instantanea(self.ana), [])
        self.assertEqual(self.inv.instantanea(self.luis), [])
        self.assertEqual(self.repo.contar_usuarios(), 2)
        for nombre in ("admin", "operario", "visitante"):
            with self.assertRaises(CredencialesInvalidasError):
                self.inv.autenticar(nombre, nombre + "123")

    def test_anadir_zona_con_cultivo_elegido(self):
        id_zona = self.inv.anadir_zona(self.ana, "Mis tomates", "Tomate")
        zona = self.inv.instantanea(self.ana)[0]
        self.assertEqual((zona["id"], zona["nombre"], zona["cultivo"]), (id_zona, "Mis tomates", "Tomate"))
        self.assertEqual(self.inv.anadir_zona(self.ana, "", "Fresa") != id_zona, True)
        self.assertEqual(self.inv.instantanea(self.ana)[1]["nombre"], "Fresa")  # nombre por defecto

    def test_cada_usuario_solo_ve_y_toca_lo_suyo(self):
        id_ana = self.inv.anadir_zona(self.ana, "Zona de Ana", "Pepino")
        self.assertEqual(self.inv.instantanea(self.luis), [])
        with self.assertRaises(ZonaNoEncontradaError):
            self.inv.eliminar_zona(self.luis, id_ana)
        with self.assertRaises(ZonaNoEncontradaError):
            self.inv.forzar_riego(self.luis, id_ana)
        with self.assertRaises(ZonaNoEncontradaError):
            self.inv.lecturas(self.luis, id_ana, "luz")
        with self.assertRaises(ZonaNoEncontradaError):
            self.inv.mover_zona(self.luis, id_ana, 10, 10)
        with self.assertRaises(ZonaNoEncontradaError):
            self.inv.nombre_zona(self.luis, id_ana)

    def test_limite_de_zonas_por_huerto(self):
        for i in range(MAX_ZONAS_HUERTO):
            self.inv.anadir_zona(self.ana, f"Zona {i}", "Lechuga")
        with self.assertRaises(HuertoError):
            self.inv.anadir_zona(self.ana, "Una más", "Lechuga")
        self.inv.anadir_zona(self.luis, "Otra persona sí puede", "Lechuga")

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
        self.assertEqual(self.inv.instantanea(self.ana), [])
        self.assertEqual(self.repo.ultimas_lecturas(id_zona, "luz"), [])  # sin lecturas huérfanas

    def test_las_zonas_se_conservan_al_reiniciar(self):
        self.inv.anadir_zona(self.ana, "Persistente", "Cebolla")
        self.inv.detener()
        otro = Invernadero(intervalo=0.05)  # como arrancar la aplicación de nuevo
        try:
            self.assertEqual([z["nombre"] for z in otro.instantanea(self.ana)], ["Persistente"])
            self.assertEqual(otro.instantanea(self.luis), [])
        finally:
            otro.detener()

    def test_horario_y_riego_son_de_cada_huerto(self):
        self.inv.configurar_horario(self.ana, "08:00", "18:00")
        self.assertEqual(self.inv.horario_iluminacion(self.ana)["inicio"], "08:00")
        self.assertEqual(self.inv.horario_iluminacion(self.luis)["inicio"], "06:00")
        self.inv.configurar_riego(self.ana, "09:30", 12)
        self.assertEqual(self.inv.programa_riego(self.ana)["horas"], "09:30")
        self.assertNotEqual(self.inv.programa_riego(self.luis)["horas"], "09:30")

    def test_posiciones_solo_de_las_zonas_propias(self):
        id_ana = self.inv.anadir_zona(self.ana, "A", "Tomate")
        self.inv.mover_zona(self.ana, id_ana, 100, 50)
        self.assertEqual(self.inv.posiciones_zonas(self.ana), {id_ana: (100.0, 50.0)})
        self.assertEqual(self.inv.posiciones_zonas(self.luis), {})
        self.inv.restablecer_posiciones(self.ana)
        self.assertEqual(self.inv.posiciones_zonas(self.ana), {})

    def test_las_alarmas_son_de_cada_huerto(self):
        self.inv.iniciar()
        id_ana = self.inv.anadir_zona(self.ana, "Calor", "Tomate")
        self.inv._zona(self.ana.huerto, id_ana).sensores[0].forzar(15)
        for _ in range(60):
            time.sleep(0.1)
            if self.inv.alarmas(self.ana):
                break
        self.assertTrue(self.inv.alarmas(self.ana))
        self.assertEqual(self.inv.alarmas(self.luis), [])
        with self.assertRaises(TransicionAlarmaError):  # Luis no puede reconocer una alarma ajena
            self.inv.reconocer_alarma(self.inv.alarmas(self.ana)[0]["id"], self.luis)

    def test_restablecer_no_borra_posiciones_de_ids_con_prefijo_comun(self):
        propia = self.inv.anadir_zona(self.ana, "A", "Tomate")
        self.assertEqual(propia, "z1")
        self.repo.crear_zona("z10", "luis", "B", "Fresa")
        self.repo.guardar_config("pos_z10", "200,100")
        self.inv.mover_zona(self.ana, propia, 100, 50)
        self.inv.restablecer_posiciones(self.ana)
        self.assertEqual(self.repo.obtener_config("pos_z10"), "200,100")

    def test_eventos_solo_del_usuario(self):
        self.inv.anadir_zona(self.ana, "Privada", "Tomate")
        self.assertTrue(all(f["usuario"] == "ana" for f in self.inv.eventos(self.ana)))
        self.assertFalse(any(f["accion"] == "Añadir zona" for f in self.inv.eventos(self.luis)))


if __name__ == "__main__":
    unittest.main()
