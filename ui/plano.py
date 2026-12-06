"""Plano del invernadero: dibujo SVG, estilos y zoom/arrastre con el ratón."""

from nicegui import ui

EMOJI_CULTIVO = {"Tomate": "🍅", "Lechuga": "🥬", "Zanahoria": "🥕", "Pimiento": "🫑", "Fresa": "🍓"}

# Medidas del plano (unidades del dibujo SVG)
ANCHO_PLANO, ALTO_PLANO = 1000, 560
ANCHO_ZONA, ALTO_ZONA = 310, 230
BORDE = 20  # margen entre la pared del invernadero y las zonas
COLUMNAS = 3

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

JS = r"""
<script>
(function () {
  const ANCHO = __ANCHO__, ALTO = __ALTO__, W = __W__, H = __H__, BORDE = __BORDE__;
  let escala = 1, x = 0, y = 0, panning = false, movido = 0, ix = 0, iy = 0;
  let moviendo = null, pendiente = null;  // zona que se arrastra / acaba de soltarse
  function aplicar() {
    document.querySelectorAll('.plano-lienzo').forEach(l => {
      l.style.transform = `translate(${x}px, ${y}px) scale(${escala})`;
    });
  }
  function puntoSvg(e) {
    const svg = document.querySelector('.plano-lienzo svg');
    const pt = svg.createSVGPoint(); pt.x = e.clientX; pt.y = e.clientY;
    return pt.matrixTransform(svg.getScreenCTM().inverse());
  }
  function colocar(zona) {
    const el = document.querySelector(`[data-zona="${zona.id}"]`);
    if (el) el.setAttribute('transform', `translate(${zona.x},${zona.y})`);
  }
  // El plano se redibuja cada segundo: mientras se arrastra (o justo tras soltar,
  // hasta que el servidor confirma) se vuelve a poner la zona donde la dejó el usuario.
  new MutationObserver(() => {
    const z = moviendo || pendiente;
    if (z) colocar(z);
  }).observe(document.documentElement, { childList: true, subtree: true });

  window.planoZoom = function (f) { escala = Math.min(4, Math.max(0.6, escala * f)); aplicar(); };
  window.planoReset = function () { escala = 1; x = 0; y = 0; aplicar(); };
  document.addEventListener('wheel', e => {
    if (!e.target.closest('.plano-visor')) return;
    if (!(e.ctrlKey || e.metaKey)) return;  // sin Ctrl/Cmd la página hace scroll normal
    e.preventDefault(); window.planoZoom(e.deltaY < 0 ? 1.1 : 0.9);
  }, { passive: false });
  document.addEventListener('pointerdown', e => {
    if (!e.target.closest('.plano-visor') || e.target.closest('button')) return;
    movido = 0; ix = e.clientX; iy = e.clientY;
    const z = e.target.closest('[data-zona]');
    if (z && window.planoEditable) {
      const m = /translate\(([-\d.]+),\s*([-\d.]+)\)/.exec(z.getAttribute('transform'));
      const p = puntoSvg(e);
      moviendo = { id: z.dataset.zona, dx: p.x - parseFloat(m[1]), dy: p.y - parseFloat(m[2]),
                   x: parseFloat(m[1]), y: parseFloat(m[2]), movido: false };
      pendiente = null;
    } else {
      panning = true;
    }
  });
  document.addEventListener('pointermove', e => {
    const mx = e.clientX - ix, my = e.clientY - iy;
    ix = e.clientX; iy = e.clientY; movido += Math.abs(mx) + Math.abs(my);
    if (moviendo) {
      if (movido < 6 && !moviendo.movido) return;
      moviendo.movido = true;
      const p = puntoSvg(e);
      moviendo.x = Math.round(Math.min(ANCHO - BORDE - W, Math.max(BORDE, p.x - moviendo.dx)));
      moviendo.y = Math.round(Math.min(ALTO - BORDE - H, Math.max(BORDE, p.y - moviendo.dy)));
      colocar(moviendo);
    } else if (panning) {
      x += mx; y += my; aplicar();
    }
  });
  document.addEventListener('pointerup', e => {
    if (moviendo) {
      const z = moviendo; moviendo = null;
      if (z.movido) {
        pendiente = z; setTimeout(() => { if (pendiente === z) pendiente = null; }, 3000);
        emitEvent('zona_mover', { id: z.id, x: z.x, y: z.y });
      } else {
        emitEvent('zona_click', { id: z.id });
      }
      return;
    }
    if (!panning) return;
    panning = false;
    if (movido < 6) {
      const z = e.target.closest('[data-zona]');
      if (z) emitEvent('zona_click', { id: z.dataset.zona });
    }
  });
})();
</script>
"""

def preparar_pagina(editable: bool = False) -> None:
    """Añade estilos y JavaScript del plano a la página actual."""
    js = (JS.replace("__ANCHO__", str(ANCHO_PLANO)).replace("__ALTO__", str(ALTO_PLANO))
          .replace("__W__", str(ANCHO_ZONA)).replace("__H__", str(ALTO_ZONA))
          .replace("__BORDE__", str(BORDE)))
    ui.add_head_html(CSS + js)
    ui.add_head_html(f"<script>window.planoEditable = {'true' if editable else 'false'};</script>")

def texto_estado_riego(riego: dict) -> str:
    if riego["estado"] == "Activo":
        return "activo en manual" if riego["manual"] else "activo en automático"
    return riego["estado"].lower()
  
def posicion_defecto(indice: int) -> tuple:
    """Reparto en cuadrícula: 3 zonas por fila."""
    columna, fila = indice % COLUMNAS, indice // COLUMNAS
    return (BORDE + columna * (ANCHO_ZONA + 15), BORDE + fila * (ALTO_ZONA + 25))


def _zona_svg(zona: dict, x: float, y: float) -> str:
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
        etiqueta_luz = "fuera de horario"
    else:
        etiqueta_luz = "apagada"

    gotas = "".join(
        f'<text class="gota" x="{x_gota}" y="140" font-size="16" '
        f'style="animation-delay: {retraso}s">💧</text>'
        for x_gota, retraso in ((200, 0), (232, 0.4), (264, 0.8))
    ) if riego_on else ""

    return f"""
    <g class="zona {clase}" data-zona="{zona['id']}" transform="translate({x:g},{y:g})">
      <rect class="base" x="0" y="0" width="{ANCHO_ZONA}" height="{ALTO_ZONA}" rx="14"/>
      <text x="16" y="34" font-size="21" font-weight="bold" fill="#1b1b1b">{emoji} {zona['nombre']}</text>
      <text x="16" y="60" font-size="16" font-weight="bold" fill="{color_estado}">● {zona['estado']}</text>
      <line x1="16" y1="74" x2="{ANCHO_ZONA - 16}" y2="74" stroke="#2e7d32" opacity=".25"/>
      <text x="16" y="104" font-size="18" fill="#1b1b1b">🌡 {texto_t}</text>
      <text x="160" y="104" font-size="18" fill="#1b1b1b">💧 {texto_h}</text>
      <text x="16" y="132" font-size="18" fill="#1b1b1b">☀️ {texto_l}</text>
      <text class="{'giro' if vent_on else 'apagado'}" x="16" y="168" font-size="20">🌀</text>
      <text x="46" y="168" font-size="15" fill="#1b1b1b">Ventilación {estado_vent}</text>
      {gotas}
      <text class="{'' if riego_on else 'apagado'}" x="16" y="192" font-size="20">🚿</text>
      <text x="46" y="192" font-size="15" fill="#1b1b1b">Riego {etiqueta_riego}</text>
      <text class="{'' if lampara_on else 'apagado'}" x="16" y="216" font-size="20">💡</text>
      <text x="46" y="216" font-size="15" fill="#1b1b1b">Iluminación {etiqueta_luz}</text>
    </g>"""


def svg_plano(zonas: list, posiciones: dict = None) -> str:
    """Dibuja el invernadero. 'posiciones' = {id_zona: (x, y)} guardadas por el administrador."""
    posiciones = posiciones or {}
    zonas_svg = "".join(
        _zona_svg(zona, *posiciones.get(zona["id"], posicion_defecto(i)))
        for i, zona in enumerate(zonas)
    )
    return f"""
    <svg viewBox="0 0 {ANCHO_PLANO} {ALTO_PLANO}" xmlns="http://www.w3.org/2000/svg"
         font-family="Roboto, sans-serif">
      <rect x="6" y="6" width="{ANCHO_PLANO - 12}" height="{ALTO_PLANO - 12}" rx="16"
            fill="#f1f8e9" stroke="#2e7d32" stroke-width="6"/>
      {zonas_svg}
    </svg>"""
