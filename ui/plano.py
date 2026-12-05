"""Plano del invernadero: dibujo SVG, estilos y zoom/arrastre con el ratón."""

from nicegui import ui

EMOJI_CULTIVO = {"Tomate": "🍅", "Lechuga": "🥬"}

CSS = """
<style>
.plano-visor { position: relative; overflow: hidden; border-radius: 12px;
               border: 1px solid #a5d6a7; background: #f9fbe7; touch-action: none;
               cursor: grab; user-select: none; }
.plano-visor:active { cursor: grabbing; }
.plano-lienzo { transform-origin: 0 0; }
.plano-lienzo svg { width: 100%; height: auto; display: block; }
.zona { cursor: pointer; }
.zona rect.base { stroke: #2e7d32; stroke-width: 3; transition: filter .2s; }
.zona:hover rect.base { filter: brightness(0.93); stroke-width: 5; }
.zona-ok rect.base { fill: #c8e6c9; }
.zona-alerta rect.base { fill: #ffcdd2; stroke: #c62828; animation: pulso 1.2s ease-in-out infinite; }
.giro { transform-box: fill-box; transform-origin: center; animation: giro 0.8s linear infinite; }
.gota { animation: caer 1.1s linear infinite; }
.apagado { opacity: 0.3; }
@keyframes giro { to { transform: rotate(360deg); } }
@keyframes caer { 0% { transform: translateY(0); opacity: 0; } 30% { opacity: 1; }
                  100% { transform: translateY(40px); opacity: 0; } }
@keyframes pulso { 50% { fill: #ef9a9a; } }
</style>
"""

JS = """
<script>
(function () {
  let escala = 1, x = 0, y = 0, arrastrando = false, movido = 0, ix = 0, iy = 0;
  function aplicar() {
    document.querySelectorAll('.plano-lienzo').forEach(l => {
      l.style.transform = `translate(${x}px, ${y}px) scale(${escala})`;
    });
  }
  window.planoZoom = function (f) { escala = Math.min(4, Math.max(0.6, escala * f)); aplicar(); };
  window.planoReset = function () { escala = 1; x = 0; y = 0; aplicar(); };
  document.addEventListener('wheel', e => {
    if (!e.target.closest('.plano-visor')) return;
    e.preventDefault(); window.planoZoom(e.deltaY < 0 ? 1.1 : 0.9);
  }, { passive: false });
  document.addEventListener('pointerdown', e => {
    if (!e.target.closest('.plano-visor') || e.target.closest('button')) return;
    arrastrando = true; movido = 0; ix = e.clientX; iy = e.clientY;
  });
  document.addEventListener('pointermove', e => {
    if (!arrastrando) return;
    const dx = e.clientX - ix, dy = e.clientY - iy;
    ix = e.clientX; iy = e.clientY; movido += Math.abs(dx) + Math.abs(dy);
    x += dx; y += dy; aplicar();
  });
  document.addEventListener('pointerup', e => {
    if (!arrastrando) return;
    arrastrando = false;
    if (movido < 6) {
      const z = e.target.closest('[data-zona]');
      if (z) emitEvent('zona_click', { id: z.dataset.zona });
    }
  });
})();
</script>
"""


def preparar_pagina() -> None:
    """Añade estilos y JavaScript del plano a la página actual."""
    ui.add_head_html(CSS + JS)

def texto_estado_riego(riego: dict) -> str:
    if riego["estado"] == "Activo":
        return "activo en manual" if riego["manual"] else "activo en automático"
    return riego["estado"].lower()
  
def _zona_svg(zona: dict, x: int) -> str:
    normal = zona["estado"] == "Normal"
    clase = "zona-ok" if normal else "zona-alerta"
    color_estado = "#2e7d32" if normal else "#c62828"
    emoji = EMOJI_CULTIVO.get(zona["cultivo"], "🌱")

    temp, unidad_t = zona["lecturas"].get("temperatura", (None, "°C"))
    hum, unidad_h = zona["lecturas"].get("humedad", (None, "%"))
    luz, unidad_l = zona["lecturas"].get("luz", (None, "lux"))
    texto_l = "—" if luz is None else f"{luz:,.0f} {unidad_l}".replace(",", ".")
    texto_t = "—" if temp is None else f"{temp:g} {unidad_t}"
    texto_h = "—" if hum is None else f"{hum:g} {unidad_h}"

    actuadores = {a["nombre"]: a for a in zona["actuadores"]}
    vent = actuadores.get("Ventilación", {"estado": "Apagado"})
    riego = actuadores.get("Riego", {"estado": "Apagado", "manual": False})
    vent_on = vent["estado"] == "Activo"
    estado_vent = {"Activo": "activa", "Apagado": "apagada", "Averiado": "averiada"}[vent["estado"]]
    riego_on = riego["estado"] == "Activo"
    etiqueta_riego = texto_estado_riego(riego)
    lampara = actuadores.get("Iluminación", {"estado": "Apagado"})
    lampara_on = lampara["estado"] == "Activo"
    if lampara_on:
        etiqueta_luz = "activa"
    elif lampara["estado"] == "Averiado":
        etiqueta_luz = "averiada"
    elif not zona.get("en_horario", True):
        etiqueta_luz = "apagada (fuera de horario)"
    else:
        etiqueta_luz = "apagada"

    return f"""
    <g class="zona {clase}" data-zona="{zona['id']}" transform="translate({x},0)">
      <rect class="base" x="0" y="128" width="330" height="230" rx="14"/>
      <text x="16" y="161" font-size="21" font-weight="bold" fill="#1b1b1b">{emoji} {zona['nombre']}</text>
      <text x="16" y="188" font-size="16" font-weight="bold" fill="{color_estado}">● {zona['estado']}</text>
      <line x1="16" y1="202" x2="314" y2="202" stroke="#2e7d32" opacity=".25"/>
      <text x="16" y="232" font-size="18" fill="#1b1b1b">🌡 {texto_t}</text>
      <text x="172" y="232" font-size="18" fill="#1b1b1b">💧 {texto_h}</text>
      <text x="16" y="260" font-size="18" fill="#1b1b1b">☀️ {texto_l}</text>
      <text class="{'giro' if vent_on else 'apagado'}" x="16" y="296" font-size="20">🌀</text>
      <text x="46" y="296" font-size="15" fill="#1b1b1b">Ventilación {estado_vent}</text>
      <text class="{'' if riego_on else 'apagado'}" x="16" y="320" font-size="20">🚿</text>
      <text x="46" y="320" font-size="15" fill="#1b1b1b">Riego {etiqueta_riego}</text>
      <text class="{'' if lampara_on else 'apagado'}" x="16" y="344" font-size="20">💡</text>
      <text x="46" y="344" font-size="15" fill="#1b1b1b">Iluminación {etiqueta_luz}</text>
    </g>"""


def svg_plano(zonas: list) -> str:
    posiciones = [50, 420]
    zonas_svg = "".join(_zona_svg(zona, x) for zona, x in zip(zonas, posiciones))

    return f"""
    <svg viewBox="0 0 800 400" xmlns="http://www.w3.org/2000/svg" font-family="Roboto, sans-serif">
      <path d="M30 108 L400 24 L770 108 L770 380 L30 380 Z" fill="#f1f8e9"
            stroke="#2e7d32" stroke-width="6" stroke-linejoin="round"/>
      <line x1="400" y1="128" x2="400" y2="358" stroke="#2e7d32" stroke-width="3"
            stroke-dasharray="10 8"/>
      {zonas_svg}
    </svg>
    """