"""Consultas y exportaciones que alimentan el panel profesional."""
from datetime import timedelta

from core.excepciones import ConfiguracionInvalidaError, ZonaNoEncontradaError
from core.invernadero import Invernadero
from core.cultivo import CATALOGO
from tests.base import ConBaseDatos, Reloj
from ui.exportacion import csv_exportar, pdf_historial
from ui.plano import _texto_cabecera
from ui.presentacion import minigrafica, motivo_alerta


class TestConsultasProfesionales(ConBaseDatos):
    def setUp(self):
        super().setUp()
        self.reloj = Reloj()
        self.inv = Invernadero(reloj=self.reloj, semilla=5)
        self.ana = self.inv.registrar("ana", "secreto1")
        self.luis = self.inv.registrar("luis", "secreto1")
        self.zona = self.inv.anadir_zona(self.ana, "Tomates", "Tomate")

    def tearDown(self):
        self.inv.detener()
        super().tearDown()

    def test_historial_periodo_y_salud_ignoran_datos_antiguos_y_luz_nocturna(self):
        ahora = self.reloj().isoformat()
        ayer = (self.reloj() - timedelta(hours=25)).isoformat()
        for ts, variable, valor in [(ayer, "temperatura", 90),
                                     (ahora, "temperatura", 22),
                                     (ahora, "humedad", 70)]:
            self.repo.guardar_lectura(self.zona, variable, valor, ts)
        noche = self.reloj().replace(hour=2).isoformat()
        self.repo.guardar_lectura(self.zona, "luz", 0, noche)
        datos = self.inv.lecturas_periodo(self.ana, self.zona, "temperatura", 24)
        self.assertEqual(len(datos["filas"]), 1)
        self.assertEqual(self.inv.indicadores_zonas(self.ana)[self.zona]["salud"], 100)
        with self.assertRaises(ZonaNoEncontradaError):
            self.inv.lecturas_periodo(self.luis, self.zona, "temperatura", 24)
        with self.assertRaises(ConfiguracionInvalidaError):
            self.inv.lecturas_periodo(self.ana, self.zona, "temperatura", 48)

    def test_actividad_filtrada_paginada_y_aislada(self):
        for i in range(25):
            self.repo.registrar_evento("ana", "Mover zona" if i % 2 else "Añadir zona",
                                       str(i), ts="2026-12-05T12:00:00")
        self.repo.registrar_evento("luis", "Mover zona", "privado", ts="2026-12-05T12:00:00")
        pagina = self.inv.actividad(self.ana, accion="Mover zona", fecha_inicio="2026-12-05",
                                   fecha_fin="2026-12-05", pagina=2, tamano=5)
        self.assertEqual((pagina["total"], len(pagina["filas"]), pagina["paginas"]), (12, 5, 3))
        self.assertTrue(all(f["usuario"] == "ana" for f in pagina["filas"]))
        self.assertEqual(self.inv.actividad(self.luis, accion="Mover zona")["total"], 1)
        with self.assertRaises(ConfiguracionInvalidaError):
            self.inv.actividad(self.ana, fecha_inicio="2026-12-06", fecha_fin="2026-12-05")

    def test_presentacion_y_exportaciones(self):
        zona = self.inv.instantanea(self.ana)[0]
        zona["lecturas"]["temperatura"] = (31, "°C")
        self.assertEqual(motivo_alerta(zona), "Temperatura alta · 31 °C · máx. 28 °C")
        svg = minigrafica([{"valor": 20}, {"valor": 23}], (18, 28), "Tomates")
        self.assertIn('role="img"', svg)
        self.assertIn('232.0,', minigrafica([{"valor": 22}], (18, 28), "Tomates"))
        csv = csv_exportar(("Acción",), [("=HYPERLINK(1)",)])
        self.assertIn(b"'=HYPERLINK(1)", csv)
        pdf = pdf_historial("Tomates", "24 horas",
                            [{"ts": "2026-12-05T12:00:00", "valor": 22.0}], (18, 28))
        self.assertTrue(pdf.startswith(b"%PDF-1.4"))
        self.assertIn(b"startxref", pdf)

    def test_contraste_aa_de_tema_y_cabeceras_de_cultivo(self):
        def luminancia(color):
            canales = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            lineales = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
                        for v in canales]
            return sum(a * b for a, b in zip(lineales, (.2126, .7152, .0722)))

        def ratio(a, b):
            alto, bajo = sorted((luminancia(a), luminancia(b)), reverse=True)
            return (alto + .05) / (bajo + .05)

        self.assertGreaterEqual(ratio("#176244", "#ffffff"), 4.5)
        self.assertGreaterEqual(ratio("#edf5ef", "#101c19"), 4.5)
        self.assertGreaterEqual(ratio("#c4d7cb", "#101c19"), 4.5)
        for cultivo in CATALOGO.values():
            self.assertGreaterEqual(ratio(cultivo.color, _texto_cabecera(cultivo.color)),
                                    4.5, cultivo.nombre)
