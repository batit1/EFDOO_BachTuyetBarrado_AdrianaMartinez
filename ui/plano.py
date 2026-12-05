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
    if (movido < 6) {                      // un clic, no un arrastre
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


def _zona_svg(zona: dict, x: int) -> str:
    normal = zona["estado"] == "Normal"
    clase = "zona-ok" if normal else "zona-alerta"
    color_estado = "#2e7d32" if normal else "#c62828"
    emoji = EMOJI_CULTIVO.get(zona["cultivo"], "🌱")
    temp = zona["lecturas"].get("temperatura", (None, "°C"))
    hum = zona["lecturas"].get("humedad", (None, "%"))
    texto_t = "—" if temp[0] is None else f"{temp[0]} {temp[1]}"
    texto_h = "—" if hum[0] is None else f"{hum[0]} {hum[1]}"
    act = {a["nombre"]: a for a in zona["actuadores"]}
    vent = act.get("Ventilación", {"estado": "Apagado", "manual": False})
    riego = act.get("Riego", {"estado": "Apagado", "manual": False})
    vent_on = vent["estado"] == "Activo"
    riego_on = riego["estado"] == "Activo"

    plantas = "".join(
        f'<text x="{16 + i * 38}" y="282" font-size="28">{emoji}</text>' for i in range(8))
    gotas = ""
    if riego_on:
        gotas = "".join(
            f'<text class="gota" x="{40 + i * 90}" y="215" font-size="20" '
            f'style="animation-delay:{i * 0.3}s">💧</text>' for i in range(4))
    etiqueta_riego = "Riego (manual)" if riego["manual"] and riego_on else "Riego"

    return f"""
    <g class="zona {clase}" data-zona="{zona['id']}" transform="translate({x},0)">
      <rect class="base" x="0" y="165" width="330" height="225" rx="14"/>
      <text x="16" y="197" font-size="21" font-weight="bold" fill="#1b1b1b">{zona['nombre']} · {zona['cultivo']}</text>
      <text x="16" y="228" font-size="17" font-weight="bold" fill="{color_estado}">● {zona['estado']}</text>
      {gotas}{plantas}
      <text x="16" y="326" font-size="18" fill="#1b1b1b">🌡 {texto_t}    💧 {texto_h}</text>
      <text class="{'giro' if vent_on else 'apagado'}" x="16" y="365" font-size="22">🌀</text>
      <text x="46" y="365" font-size="15" fill="#1b1b1b">Ventilación {'activa' if vent_on else 'apagada'}</text>
      <text class="{'' if riego_on else 'apagado'}" x="190" y="365" font-size="22">🚿</text>
      <text x="220" y="365" font-size="15" fill="#1b1b1b">{etiqueta_riego}</text>
    </g>"""


def svg_plano(zonas: list) -> str:
    posiciones = [50, 420]
    zonas_svg = "".join(_zona_svg(z, posiciones[i]) for i, z in enumerate(zonas[:2]))
    return f"""
    <svg viewBox="0 0 800 420" xmlns="http://www.w3.org/2000/svg" font-family="Roboto, sans-serif">
      <path d="M30 150 L400 30 L770 150 L770 405 L30 405 Z" fill="#f1f8e9"
            stroke="#2e7d32" stroke-width="6" stroke-linejoin="round"/>
      <line x1="400" y1="40" x2="400" y2="405" stroke="#2e7d32" stroke-width="3"
            stroke-dasharray="10 8"/>
      <text x="400" y="110" font-size="26" font-weight="bold" fill="#2e7d32"
            text-anchor="middle">🌱 Invernadero</text>
      {zonas_svg}
    </svg>"""
