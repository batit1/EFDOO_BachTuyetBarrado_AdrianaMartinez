"""Plano del invernadero: dibujo SVG, estilos y zoom/arrastre con el ratón."""

from datetime import datetime
from html import escape

from nicegui import ui

_ahora = datetime.now  # se puede sustituir en pruebas

# Medidas del plano (unidades del dibujo SVG)
ANCHO_PLANO, ALTO_PLANO = 1000, 600
ANCHO_ZONA, ALTO_ZONA = 310, 262
BORDE = 20  # margen entre la pared del invernadero y las zonas
COLUMNAS = 3

CSS = """
<style>
.plano-visor { position: relative; overflow: hidden; border-radius: 14px;
               border: 1px solid #a5d6a7; background: #dcedc8; touch-action: none;
               cursor: grab; user-select: none; box-shadow: 0 4px 18px rgba(0,0,0,.15); }
.plano-visor:active { cursor: grabbing; }
.plano-lienzo { transform-origin: 0 0; }
.plano-lienzo svg { width: 100%; height: auto; display: block; }
.zona { cursor: pointer; transition: filter .2s; }
.zona .sombra { fill: rgba(0,0,0,.18); filter: blur(5px); }
.zona rect.base { stroke: #2e7d32; stroke-width: 2.5; fill: #fcfdf9; }
.zona:hover { filter: brightness(1.04) drop-shadow(0 6px 10px rgba(0,0,0,.25)); }
.zona:hover rect.base { stroke-width: 4; }
.zona:focus { outline: none; }
.zona:focus rect.base { stroke: #1565c0; stroke-width: 5; }
.zona-alerta rect.base { stroke: #c62828; stroke-width: 3.5; animation: pulso 1.2s ease-in-out infinite; }
.giro { transform-box: fill-box; transform-origin: center; animation: giro 0.8s linear infinite; }
.gota { animation: caer 1.1s linear infinite; }
.brillo { animation: brillar 1.6s ease-in-out infinite; }
.apagado { opacity: 0.35; }
@keyframes giro { to { transform: rotate(360deg); } }
@keyframes caer { 0% { transform: translateY(0); opacity: 0; } 30% { opacity: 1; }
                  100% { transform: translateY(30px); opacity: 0; } }
@keyframes pulso { 50% { fill: #ffd9d6; } }
@keyframes brillar { 50% { opacity: .55; } }
.zona .vista-movil { display: none; }
@media (max-width: 599px) {
  .zona .detalle-zona { display: none; }
  .zona .vista-movil { display: inline; }
  .plano-visor { touch-action: pan-y; }
}
@media (prefers-reduced-motion: reduce) {
  .giro, .gota, .brillo, .zona-alerta rect.base { animation: none; }
}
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
  // Conserva los nodos: CSS mantiene la animación y el teclado mantiene el foco.
  const clave = n => n.nodeType === 1 && (n.getAttribute('data-clave') || n.getAttribute('data-zona'));
  function sincronizar(actual, nuevo) {
    if (actual.nodeType !== 1) {
      if (actual.nodeValue !== nuevo.nodeValue) actual.nodeValue = nuevo.nodeValue;
      return;
    }
    const arrastrada = moviendo || pendiente;
    for (const a of [...actual.attributes]) {
      if (!nuevo.hasAttribute(a.name)) actual.removeAttribute(a.name);
    }
    for (const a of nuevo.attributes) {
      if (a.name === 'transform' && arrastrada && actual.dataset.zona === arrastrada.id) continue;
      if (actual.getAttribute(a.name) !== a.value) actual.setAttribute(a.name, a.value);
    }
    const anteriores = [...actual.childNodes], usados = new Set();
    let cursor = actual.firstChild;
    for (const hijo of nuevo.childNodes) {
      const k = clave(hijo);
      let existente = anteriores.find(n => !usados.has(n) && clave(n) === k &&
        n.nodeType === hijo.nodeType && n.nodeName === hijo.nodeName);
      if (existente) {
        usados.add(existente);
        if (existente !== cursor) actual.insertBefore(existente, cursor);
        sincronizar(existente, hijo);
      } else {
        existente = hijo.cloneNode(true);
        actual.insertBefore(existente, cursor);
      }
      cursor = existente.nextSibling;
    }
    for (const anterior of anteriores) if (!usados.has(anterior)) anterior.remove();
  }
  window.actualizarPlano = function (contenido) {
    const actual = document.querySelector('.plano-lienzo svg');
    if (!actual) return;
    const documento = new DOMParser().parseFromString(contenido, 'image/svg+xml');
    if (documento.querySelector('parsererror')) return;
    sincronizar(actual, documento.documentElement);
  };

  window.planoZoom = function (f) { escala = Math.min(4, Math.max(0.6, escala * f)); aplicar(); };
  window.planoReset = function () { escala = 1; x = 0; y = 0; aplicar(); };
  document.addEventListener('keydown', e => {
    const zona = e.target.closest('.plano-visor [data-zona]');
    if (zona && (e.key === 'Enter' || e.key === ' ')) {
      e.preventDefault(); emitEvent('zona_click', { id: zona.dataset.zona });
    }
  });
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
  document.addEventListener('pointercancel', () => { moviendo = null; panning = false; });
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
        return f"activo ({riego.get('origen', 'automático')})"
    return riego["estado"].lower()
  
def posicion_defecto(indice: int) -> tuple:
    """Reparto en cuadrícula: 3 zonas por fila."""
    columna, fila = indice % COLUMNAS, indice // COLUMNAS
    return (BORDE + columna * (ANCHO_ZONA + 15), BORDE + fila * (ALTO_ZONA + 20))


def _limitar(x: float, y: float) -> tuple:
    """Mantiene la zona dentro del invernadero (por si cambian las medidas)."""
    return (min(max(x, BORDE), ANCHO_PLANO - BORDE - ANCHO_ZONA),
            min(max(y, BORDE), ALTO_PLANO - BORDE - ALTO_ZONA))


def _barra(y: int, icono: str, valor, minimo: float, maximo: float,
           texto: str, esperado: bool = False) -> str:
    """Barra con la franja ideal en verde y un marcador con el valor actual."""
    ancho, x0 = 142, 42
    margen = (maximo - minimo) * 0.6
    bajo, alto = minimo - margen, maximo + margen

    def fraccion(v: float) -> float:
        return min(1.0, max(0.0, (v - bajo) / (alto - bajo)))

    ideal_x = x0 + ancho * fraccion(minimo)
    ideal_w = ancho * (fraccion(maximo) - fraccion(minimo))
    marcador = ""
    if valor is not None:
        dentro = minimo <= valor <= maximo
        color = "#2e7d32" if dentro else ("#90a4ae" if esperado else "#c62828")
        marcador = (f'<circle cx="{x0 + ancho * fraccion(valor):.1f}" cy="{y}" r="7" '
                    f'fill="{color}" stroke="#fff" stroke-width="2"/>')
    return f"""
      <text x="14" y="{y + 5}" font-size="15">{icono}</text>
      <rect x="{x0}" y="{y - 4}" width="{ancho}" height="8" rx="4" fill="#e3e8e0"/>
      <rect x="{ideal_x:.1f}" y="{y - 4}" width="{ideal_w:.1f}" height="8" rx="4" fill="#a5d6a7"/>
      {marcador}
      <text x="{x0 + ancho + 12}" y="{y + 5}" font-size="13" font-weight="bold" fill="#1b1b1b">{texto}</text>"""


def _dispositivo(cx: int, icono: str, nombre: str, estado: str, encendido: bool,
                 giro: bool = False, extra: str = "") -> str:
    clase = "giro" if (encendido and giro) else ("" if encendido else "apagado")
    color = "#2e7d32" if encendido else "#78909c"
    return f"""
      {extra}
      <text data-clave="dispositivo-{cx}" class="{clase}" x="{cx}" y="228" font-size="24" text-anchor="middle">{icono}</text>
      <text x="{cx}" y="244" font-size="11" font-weight="bold" text-anchor="middle" fill="#37474f">{nombre}</text>
      <text x="{cx}" y="257" font-size="10.5" text-anchor="middle" fill="{color}">{escape(estado)}</text>"""


def _texto_cabecera(color: str) -> str:
    try:
        canales = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        lineales = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in canales]
        luminancia = sum(a * b for a, b in zip(lineales, (.2126, .7152, .0722)))
    except (ValueError, IndexError):
        return "#ffffff"
    return "#ffffff" if (1.05 / (luminancia + .05)) >= 4.5 else "#000000"


def _zona_svg(zona: dict, x: float, y: float) -> str:
    normal = zona["estado"] == "Normal"
    clase = "zona-ok" if normal else "zona-alerta"
    color_estado = "#2e7d32" if normal else "#c62828"
    color = escape(zona.get("color", "#43a047"), quote=True)
    tinta = _texto_cabecera(color)
    emoji = escape(zona.get("emoji", "🌱"))
    nombre = escape(zona["nombre"])
    nombre_corto = escape(zona["nombre"] if len(zona["nombre"]) <= 18 else zona["nombre"][:17] + "…")
    if len(zona["nombre"]) > 18:
        primera = escape(zona["nombre"][:16])
        segunda = escape(zona["nombre"][16:])
        titulo_svg = (f'<text x="16" y="18" font-size="14" font-weight="bold" fill="{tinta}">'
                      f'{emoji} {primera}</text><text x="16" y="35" font-size="14" '
                      f'font-weight="bold" fill="{tinta}">{segunda}</text>')
    else:
        titulo_svg = (f'<text x="16" y="31" font-size="19" font-weight="bold" fill="{tinta}">'
                      f'{emoji} {nombre}</text>')
    en_horario = zona.get("en_horario", True)

    lecturas, rangos = zona["lecturas"], zona["rangos"]
    temp = lecturas.get("temperatura", (None, "°C"))[0]
    hum = lecturas.get("humedad", (None, "%"))[0]
    luz = lecturas.get("luz", (None, "lux"))[0]
    texto_t = "—" if temp is None else f"{temp:g} °C"
    texto_h = "—" if hum is None else f"{hum:g} %"
    texto_l = "—" if luz is None else f"{luz:,.0f} lux".replace(",", ".")

    actuadores = {a["nombre"]: a for a in zona["actuadores"]}
    vent = actuadores.get("Ventilación", {"estado": "Apagado"})
    riego = actuadores.get("Riego", {"estado": "Apagado", "manual": False})
    lampara = actuadores.get("Iluminación", {"estado": "Apagado"})
    vent_on, riego_on = vent["estado"] == "Activo", riego["estado"] == "Activo"
    lampara_on = lampara["estado"] == "Activo"

    estado_vent = {"Activo": "activa", "Apagado": "apagada", "Averiado": "averiada"}[vent["estado"]]
    if riego_on:
        estado_riego = riego.get("origen", "activo")
    else:
        estado_riego = riego["estado"].lower()
    if lampara_on:
        estado_luz = "activa"
    elif lampara["estado"] == "Averiado":
        estado_luz = "averiada"
    elif not en_horario:
        estado_luz = "fuera de horario"
    else:
        estado_luz = "apagada"

    gotas = "".join(
        f'<text data-clave="gota-{cx}" class="gota" x="{cx}" y="198" font-size="11" '
        f'style="animation-delay: {retraso}s">💧</text>'
        for cx, retraso in ((138, 0), (155, 0.4), (172, 0.8))
    ) if riego_on else ""
    brillo = ('<circle data-clave="brillo" class="brillo" cx="258" cy="220" r="19" fill="url(#brillo)"/>'
              if lampara_on else "")

    cultivos = "".join(
        f'<text x="{16 + i * 47 + desplazamiento}" y="{fila}" font-size="21">{emoji}</text>'
        for fila, desplazamiento, cuantos in ((93, 0, 6), (113, 23, 5)) for i in range(cuantos)
    )
    aviso = ('<circle data-clave="aviso" cx="288" cy="22" r="11" fill="#c62828"/>'
             '<text data-clave="aviso-texto" x="288" y="27" font-size="15" font-weight="bold" fill="#fff" '
             'text-anchor="middle">!</text>') if not normal else ""

    def rango(variable, por_defecto):
        return rangos.get(variable, por_defecto)

    barras = (
        _barra(140, "🌡", temp, *rango("temperatura", (0, 1)), texto_t)
        + _barra(164, "💧", hum, *rango("humedad", (0, 1)), texto_h)
        + _barra(188, "☀️", luz, *rango("luz", (0, 1)), texto_l,
                 esperado=(not en_horario))
    )

    return f"""
    <g class="zona {clase}" data-zona="{escape(zona['id'], quote=True)}" transform="translate({x:g},{y:g})"
       tabindex="0" role="button" aria-label="Ver detalle de {nombre}">
      <title>{nombre} · {escape(zona['estado'])}</title>
      <rect class="sombra" x="4" y="8" width="{ANCHO_ZONA}" height="{ALTO_ZONA}" rx="16"/>
      <rect data-clave="base" class="base" x="0" y="0" width="{ANCHO_ZONA}" height="{ALTO_ZONA}" rx="16"/>
      <path d="M1.5 16 A14.5 14.5 0 0 1 16 1.5 H{ANCHO_ZONA - 16} A14.5 14.5 0 0 1 {ANCHO_ZONA - 1.5} 16 V44 H1.5 Z"
            fill="{color}"/>
      <g class="detalle-zona">
      {titulo_svg}
      <text x="16" y="62" font-size="13" font-weight="bold" fill="{color_estado}">● {escape(zona['estado'])}</text>
      <rect x="10" y="70" width="{ANCHO_ZONA - 20}" height="56" rx="10" fill="url(#tierra)"/>
      {cultivos}
      {barras}
      {_dispositivo(52, "🌀", "Ventilación", estado_vent, vent_on, giro=True)}
      {_dispositivo(155, "🚿", "Riego", estado_riego, riego_on, extra=gotas)}
      {_dispositivo(258, "💡", "Iluminación", estado_luz, lampara_on, extra=brillo)}
      </g>
      <g class="vista-movil" pointer-events="none">
      <text x="{ANCHO_ZONA / 2}" y="140" font-size="96" text-anchor="middle">{emoji}</text>
      <text x="{ANCHO_ZONA / 2}" y="200" font-size="{30 if len(zona['nombre']) <= 12 else 22}" font-weight="bold"
            text-anchor="middle" fill="#1b1b1b">{nombre_corto}</text>
      <text x="{ANCHO_ZONA / 2}" y="238" font-size="22" font-weight="bold" text-anchor="middle"
            fill="{color_estado}">● {escape(zona['estado'])}</text>
      </g>
      {aviso}
    </g>"""


def _tarjeta_clima(x: float, y: float, horario: dict) -> str:
    """Tarjeta informativa: día o noche y horario de iluminación."""
    ahora = _ahora()
    dia = 7 <= ahora.hour < 19
    dentro = horario.get("en_horario", True) if horario else True
    return f"""
    <g data-clave="clima" transform="translate({x:g},{y:g})" pointer-events="none">
      <rect x="0" y="0" width="{ANCHO_ZONA}" height="{ALTO_ZONA}" rx="16" fill="{'#e3f2fd' if dia else '#1a237e'}"
            opacity="{'.55' if dia else '.8'}" stroke="{'#90caf9' if dia else '#3949ab'}" stroke-width="2"/>
      <text x="{ANCHO_ZONA / 2}" y="100" font-size="56" text-anchor="middle">{'☀️' if dia else '🌙'}</text>
      <text x="{ANCHO_ZONA / 2}" y="140" font-size="20" font-weight="bold" text-anchor="middle"
            fill="{'#1b1b1b' if dia else '#ffffff'}">{'Día' if dia else 'Noche'} · {ahora:%H:%M}</text>
      <text x="{ANCHO_ZONA / 2}" y="170" font-size="14" text-anchor="middle"
            fill="{'#37474f' if dia else '#c5cae9'}">Iluminación: {horario['inicio'] if horario else '—'} – {horario['fin'] if horario else '—'}</text>
      <text x="{ANCHO_ZONA / 2}" y="192" font-size="13" text-anchor="middle"
            fill="{'#2e7d32' if dentro and dia else ('#c5cae9' if not dia else '#78909c')}">{'dentro de horario' if dentro else 'fuera de horario'}</text>
    </g>"""


def svg_plano(zonas: list, posiciones: dict = None, horario: dict = None) -> str:
    """Dibuja el invernadero. 'posiciones' = {id_zona: (x, y)} guardadas por el propietario."""
    posiciones = posiciones or {}
    zonas_svg = "".join(
        _zona_svg(zona, *_limitar(*posiciones.get(zona["id"], posicion_defecto(i))))
        for i, zona in enumerate(zonas)
    )
    hueco = posicion_defecto(len(zonas))
    clima = _tarjeta_clima(*hueco, horario) if len(zonas) < 6 else ""
    noche = not (7 <= _ahora().hour < 19)
    velo = (f'<rect data-clave="velo" x="6" y="6" width="{ANCHO_PLANO - 12}" height="{ALTO_PLANO - 12}" rx="18" '
            'fill="#0d1b4a" opacity=".22" pointer-events="none"/>') if noche else ""
    return f"""
    <svg viewBox="0 0 {ANCHO_PLANO} {ALTO_PLANO}" xmlns="http://www.w3.org/2000/svg"
         font-family="Roboto, sans-serif">
      <defs>
        <linearGradient id="suelo" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="#e8f5e9"/><stop offset="1" stop-color="#c5e1a5"/>
        </linearGradient>
        <linearGradient id="tierra" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="#8d6e63"/><stop offset="1" stop-color="#5d4037"/>
        </linearGradient>
        <radialGradient id="brillo">
          <stop offset="0" stop-color="#fff59d" stop-opacity=".95"/>
          <stop offset="1" stop-color="#fff59d" stop-opacity="0"/>
        </radialGradient>
        <pattern id="baldosas" width="50" height="50" patternUnits="userSpaceOnUse">
          <path d="M50 0 H0 V50" fill="none" stroke="#2e7d32" stroke-opacity=".08" stroke-width="1.5"/>
        </pattern>
      </defs>
      <rect x="6" y="6" width="{ANCHO_PLANO - 12}" height="{ALTO_PLANO - 12}" rx="18"
            fill="url(#suelo)" stroke="#78909c" stroke-width="10"/>
      <rect x="11" y="11" width="{ANCHO_PLANO - 22}" height="{ALTO_PLANO - 22}" rx="14"
            fill="url(#baldosas)"/>
      <rect x="{ANCHO_PLANO / 2 - 60}" y="{ALTO_PLANO - 14}" width="120" height="10" rx="3" fill="#8d6e63"/>
      <text x="{ANCHO_PLANO / 2}" y="{ALTO_PLANO - 18}" font-size="11" fill="#546e7a" text-anchor="middle">ENTRADA</text>
      {clima}
      {zonas_svg}
      {velo}
    </svg>"""
