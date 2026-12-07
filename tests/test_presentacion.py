import unittest
from copy import deepcopy
from xml.etree import ElementTree

from ui.plano import svg_plano
from ui.presentacion import estado_variable, opciones_historial, resumen_huerto


def zona_ejemplo():
    return {"id": "z1", "nombre": "Tomates", "estado": "Normal", "cultivo": "Tomate",
            "en_horario": True, "lecturas": {"temperatura": (22, "°C"), "humedad": (60, "%"),
                                              "luz": (15000, "lux")},
            "rangos": {"temperatura": (18, 28), "humedad": (50, 80), "luz": (8000, 30000)},
            "actuadores": []}


class TestPresentacion(unittest.TestCase):
    def test_resumen_no_confunde_alarma_pendiente_con_incidencia_actual(self):
        zona = zona_ejemplo()
        self.assertEqual(resumen_huerto([zona], [])["titulo"], "Todo en orden")
        alarma = {"zona_id": "z1", "estado": "Activa"}
        resumen = resumen_huerto([zona], [alarma])
        self.assertEqual(resumen["titulo"], "Requiere atención")
        self.assertEqual(resumen["pendientes"], 1)
        self.assertIn("Tomates", resumen["detalle"])
        alarma["estado"] = "Reconocida"
        self.assertFalse(resumen_huerto([zona], [alarma])["atencion"])
        zona["estado"] = "Temperatura alta"
        self.assertTrue(resumen_huerto([zona], [alarma])["atencion"])
        self.assertEqual(resumen_huerto([zona], [alarma])["pendientes"], 0)

    def test_resumen_huerto_vacio_o_sin_lecturas_no_afirma_todo_en_orden(self):
        self.assertNotEqual(resumen_huerto([], [])["titulo"], "Todo en orden")
        zona = zona_ejemplo()
        zona["lecturas"]["temperatura"] = (None, "°C")
        self.assertEqual(resumen_huerto([zona], [])["titulo"], "Esperando lecturas")

    def test_estado_en_rango_en_los_extremos_sin_lecturas_y_fuera_de_rango(self):
        zona = zona_ejemplo()
        for valor, estado, texto in ((18, "Normal", "En rango"), (28, "Normal", "En rango"),
                                     (None, "Normal", "Esperando lectura"),
                                     (30, "Temperatura alta", "Demasiado alta"),
                                     (12, "Temperatura baja", "Demasiado baja")):
            zona["lecturas"]["temperatura"] = (valor, "°C")
            zona["estado"] = estado
            self.assertEqual(estado_variable(zona, "temperatura")[0], texto)

    def test_luz_y_riego_respetan_las_incidencias_de_la_fachada(self):
        zona = zona_ejemplo()
        zona["lecturas"]["luz"] = (0, "lux")
        zona["en_horario"] = False
        self.assertIn("Oscuridad esperada", estado_variable(zona, "luz")[0])
        zona["en_horario"] = True
        self.assertIn("ajuste automático", estado_variable(zona, "luz")[0])
        zona["lecturas"]["humedad"] = (95, "%")
        self.assertIn("ajuste automático", estado_variable(zona, "humedad")[0])
        zona["estado"] = "Humedad alta"
        self.assertEqual(estado_variable(zona, "humedad")[0], "Demasiado alta")

    def test_grafica_incluye_rango_ideal_y_lecturas_anomalas(self):
        datos = [{"ts": "2026-12-07T12:00:00", "valor": 45}]
        copia = deepcopy(datos)
        opciones = opciones_historial(datos, "Temperatura", "°C", (18, 28))
        self.assertLess(opciones["yAxis"]["min"], 18)
        self.assertGreater(opciones["yAxis"]["max"], 45)
        banda = opciones["series"][0]["markArea"]["data"][0]
        self.assertEqual((banda[0]["yAxis"], banda[1]["yAxis"]), (18, 28))
        self.assertIn("2026-12-07", opciones["xAxis"]["data"][0])
        self.assertEqual(datos, copia)

    def test_svg_escapa_nombre_id_y_estado_y_no_admite_elementos_inyectados(self):
        zona = zona_ejemplo()
        zona.update(nombre='A & B <script> "huerto"', id='z"<&', estado='Alerta <alta> & "baja"')
        dibujo = svg_plano([zona])
        raiz = ElementTree.fromstring(dibujo)
        ns = {"svg": "http://www.w3.org/2000/svg"}
        grupo = raiz.find("svg:g[@data-zona]", ns)
        self.assertEqual(grupo.attrib["data-zona"], zona["id"])
        self.assertEqual(grupo.attrib["aria-label"], "Ver detalle de " + zona["nombre"])
        self.assertIn(zona["nombre"], grupo.find("svg:title", ns).text)
        self.assertEqual(raiz.findall(".//svg:script", ns), [])

    def test_svg_conserva_claves_de_animacion_entre_lecturas(self):
        zona = zona_ejemplo()
        zona["estado"] = "Temperatura alta"
        zona["actuadores"] = [{"nombre": n, "estado": "Activo"}
                               for n in ("Ventilación", "Riego", "Iluminación")]
        def claves():
            return {n.attrib["data-clave"] for n in ElementTree.fromstring(svg_plano([zona])).iter()
                    if "data-clave" in n.attrib}
        antes = claves()
        zona["lecturas"]["temperatura"] = (32, "°C")
        self.assertEqual(antes, claves())
        self.assertTrue({"base", "dispositivo-52", "gota-138", "gota-155", "gota-172", "brillo"} <= antes)
