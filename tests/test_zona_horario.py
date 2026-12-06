import unittest
from datetime import time

from auth.usuarios import Administrador, Visitante
from core.actuadores import Iluminacion, Ventilacion
from core.cultivo import TOMATE, PerfilCultivo
from core.excepciones import HorarioInvalidoError, PermisoDenegadoError
from core.horario import GestorHorario, Horario
from core.invernadero import ConstructorZona
from core.programacion import ProgramaRiego
from core.sensores import SensorLuz
from core.zona import Zona
from tests.base import ConBaseDatos, Reloj


class TestHorario(ConBaseDatos):
    def test_horario_normal_y_que_cruza_la_medianoche(self):
        dia = Horario(time(6), time(20))
        self.assertTrue(dia.incluye(time(12)))
        self.assertFalse(dia.incluye(time(22)))
        noche = Horario(time(22), time(6))
        self.assertTrue(noche.incluye(time(23, 30)))
        self.assertTrue(noche.incluye(time(3)))
        self.assertFalse(noche.incluye(time(12)))

    def test_inicio_igual_a_fin_no_es_valido(self):
        with self.assertRaises(HorarioInvalidoError):
            Horario(time(8), time(8))

    def test_se_guarda_en_sqlite_y_sobrevive_al_reinicio(self):
        reloj = Reloj()
        GestorHorario(reloj).establecer(Administrador("admin"), "07:30", "21:15")
        otro = GestorHorario(reloj)  # como arrancar la aplicación de nuevo
        self.assertEqual(otro.horario.texto, "07:30 – 21:15")

    def test_solo_el_administrador_configura(self):
        with self.assertRaises(PermisoDenegadoError):
            GestorHorario(Reloj()).establecer(Visitante("v"), "07:00", "20:00")

    def test_hora_mal_escrita(self):
        with self.assertRaises(HorarioInvalidoError):
            GestorHorario(Reloj()).establecer(Administrador("a"), "25:99", "20:00")


class TestZonaIluminacion(ConBaseDatos):
    def setUp(self):
        super().setUp()
        self.reloj = Reloj(hora=12)
        self.gestor = GestorHorario(self.reloj)  # 06:00–20:00 por defecto
        self.sensor = SensorLuz("L", "z1", 30000, self.reloj)
        self.lampara = Iluminacion("I", "z1")
        self.zona = Zona("z1", "Test", TOMATE)
        self.zona.anadir_sensor(self.sensor)
        self.zona.anadir_actuador(self.lampara)
        self.zona.asignar_horario(self.gestor)

    def ciclo(self):
        self.sensor.relajar()
        self.sensor.aplicar_efecto(self.lampara.efecto())
        self.sensor.leer()
        self.zona.aplicar_automatismos()

    def test_enciende_la_lampara_dentro_del_horario_si_falta_luz(self):
        self.reloj.poner(19, 30)  # atardece pero aún hay horario
        self.ciclo()
        self.assertTrue(self.lampara.activo)

    def test_fuera_de_horario_no_enciende_y_no_hay_alarma(self):
        self.reloj.poner(23)
        self.ciclo()
        self.assertFalse(self.lampara.activo)
        self.assertEqual(self.zona.incidencias, [])  # oscuridad esperada

    def test_se_apaga_al_acabar_el_horario(self):
        self.reloj.poner(19, 30)
        self.ciclo()
        self.assertTrue(self.lampara.activo)
        self.reloj.poner(20, 5)
        self.ciclo()
        self.assertFalse(self.lampara.activo)

    def test_luz_alta_si_hay_incidencia(self):
        self.sensor.forzar(30000)
        self.ciclo()
        self.assertIn("Luz alta", self.zona.incidencias)

    def test_sin_lampara_la_falta_de_luz_dentro_del_horario_es_incidencia(self):
        zona = Zona("z2", "Sin lámpara", TOMATE)
        zona.anadir_sensor(self.sensor)
        zona.asignar_horario(self.gestor)
        self.sensor.leer()  # 13:00 → no es de noche; forzamos oscuridad
        self.sensor.forzar(-40000)
        self.sensor.leer()
        self.assertIn("Luz baja", zona.incidencias)


class TestProgramaRiego(ConBaseDatos):
    def test_toca_una_sola_vez_por_hora_y_zona(self):
        reloj = Reloj(hora=7, minuto=0)
        programa = ProgramaRiego(reloj)  # 07:00 y 19:00 por defecto
        self.assertTrue(programa.toca("z1"))
        self.assertFalse(programa.toca("z1"))  # ya regó en esa hora
        self.assertTrue(programa.toca("z2"))  # otra zona sí
        reloj.poner(7, 1)
        self.assertFalse(programa.toca("z1"))
        reloj.poner(19, 0)
        self.assertTrue(programa.toca("z1"))

    def test_configurar_y_persistir(self):
        reloj = Reloj()
        ProgramaRiego(reloj).establecer(Administrador("a"), "06:15, 12:00 ; 18:45", 10)
        otro = ProgramaRiego(reloj)
        self.assertEqual(otro.horas, ("06:15", "12:00", "18:45"))
        self.assertEqual(otro.duracion_s, 10)

    def test_datos_invalidos(self):
        programa = ProgramaRiego(Reloj())
        admin = Administrador("a")
        with self.assertRaises(HorarioInvalidoError):
            programa.establecer(admin, "07:00", 0)
        with self.assertRaises(HorarioInvalidoError):
            programa.establecer(admin, "mañana", 5)
        with self.assertRaises(PermisoDenegadoError):
            programa.establecer(Visitante("v"), "07:00", 5)

    def test_el_riego_programado_activa_el_riego_de_la_zona(self):
        reloj = Reloj(hora=7)
        programa = ProgramaRiego(reloj)
        zona = (ConstructorZona("z1", "Tomates").cultivo(TOMATE).sensor_humedad(70)
                .riego().construir())
        zona.asignar_programa_riego(programa)
        zona.sensores[0].leer()
        zona.aplicar_automatismos()
        riego = zona.actuadores[0]
        self.assertTrue(riego.activo)
        self.assertEqual(riego.origen, "programado")


if __name__ == "__main__":
    unittest.main()
