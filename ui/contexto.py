"""Instancia única del invernadero que comparten todas las páginas."""
from configuracion import modo_demo_activo
from core.demo import InvernaderoDemo
from core.invernadero import Invernadero

# Con MODO_DEMO=1 se usa la fachada especializada; sin la variable, el sistema es el de siempre.
invernadero = InvernaderoDemo() if modo_demo_activo() else Invernadero()