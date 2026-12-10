import html
import json
import os
import time
from datetime import datetime
from urllib.parse import quote
import requests

# ==========================================
# 1. TUS CLAVES Y WEB
# ==========================================
TRAVELPAYOUTS_TOKEN = os.environ["TRAVELPAYOUTS_TOKEN"]
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

# Pega aquí la URL de tu GitHub Pages (ejemplo: "https://tuusuario.github.io/maleta-lista")
WEB_URL = ""

# ==========================================
# 2. TUS REGLAS DE BÚSQUEDA
# ==========================================
ORIGENES = ["MAD", "BCN", "VLC", "AGP", "ALC"]
PRESUPUESTO_MAX = 120
MAX_ESCALAS = 0
MAX_ALERTAS_POR_ORIGEN = 3

DIAS_MIN = 3
DIAS_MAX = 4

FECHA_IDA_EXACTA = ""
FECHA_VUELTA_EXACTA = ""

ARCHIVO_HISTORIAL = "vuelos_enviados.json"
ARCHIVO_WEB = "chollos_web.json"

CIUDADES = {
    "MAD": "Madrid", "BCN": "Barcelona", "VLC": "Valencia", "AGP": "Málaga",
    "SVQ": "Sevilla", "BIO": "Bilbao", "PMI": "Palma de Mallorca", "ALC": "Alicante",
    "LPA": "Gran Canaria", "TFS": "Tenerife", "IBZ": "Ibiza", "SCQ": "Santiago",
    "LON": "Londres", "LHR": "Londres", "STN": "Londres", "LGW": "Londres", "LTN": "Londres",
    "PAR": "París", "CDG": "París", "ORY": "París", "BVA": "París",
    "ROM": "Roma", "FCO": "Roma", "CIA": "Roma",
    "MIL": "Milán", "MXP": "Milán", "BGY": "Milán", "LIN": "Milán",
    "VCE": "Venecia", "NAP": "Nápoles", "FLR": "Florencia", "BLQ": "Bolonia",
    "LIS": "Lisboa", "OPO": "Oporto", "FAO": "Faro",
    "BER": "Berlín", "MUC": "Múnich", "FRA": "Fráncfort",
    "AMS": "Ámsterdam", "BRU": "Bruselas", "CRL": "Bruselas",
    "DUB": "Dublín", "EDI": "Edimburgo", "MAN": "Mánchester",
    "PRG": "Praga", "VIE": "Viena", "BUD": "Budapest", "KRK": "Cracovia", "WAW": "Varsovia",
    "BTS": "Bratislava", "SOF": "Sofía", "OTP": "Bucarest", "TIA": "Tirana", "MLA": "Malta",
    "ATH": "Atenas", "IST": "Estambul", "RAK": "Marrakech", "CMN": "Casablanca",
    "ZRH": "Zúrich", "GVA": "Ginebra", "CPH": "Copenhague", "STO": "Estocolmo", "OSL": "Oslo",
}

CONSEJOS_DESTINO = {
    "Roma": "Ideal para recorrer a pie el Trastevere, el Coliseo y el Vaticano. Compra las entradas al Coliseo con antelación para evitar colas.",
    "Lisboa": "Sube al tranvía 28 a primera hora, prueba los pastéis de Belém y reserva una tarde para acercarte en tren a Sintra.",
    "Londres": "Usa tarjeta contactless en metro y bus (tiene tope diario automático) y aprovecha los museos gratuitos como el British Museum.",
    "Milán": "Perfecta para una escapada de 3 días: sube a las terrazas del Duomo y haz una excursión de un día en tren al Lago de Como.",
    "Bratislava": "Su casco antiguo se recorre cómodamente en un día y estás a menos de 1 hora en bus o tren de Viena para hacer doble visita.",
    "Palma de Mallorca": "Alquila coche un día para recorrer la Serra de Tramuntana (Valldemossa y Sóller) y disfruta de calas tranquilas fuera de temporada alta.",
    "París": "Muévete en RER y metro, sube al atardecer a Montmartre y reserva franja horaria con antelación si quieres entrar al Louvre.",
    "Budapest": "No te pierdas los balnearios Széchenyi, un paseo nocturno en barco por el Danubio y los ruin bars del barrio judío.",
    "Praga": "Cruza el Puente de Carlos al amanecer para verlo sin multitudes y sube al Castillo de Praga antes del mediodía.",
    "Marrakech": "Piérdete por los zocos de la Medina, toma un té a la menta frente a la plaza Jemaa el-Fna y regatea siempre con una sonrisa.",
}


# ==========================================
# 3. FUNCIONES AUXILIARES
# ==========================================
def nombre_ciudad(codigo):
    return CIUDADES.get(codigo, codigo)


def cargar_json(ruta, por_defecto):
    if os.path.exists(ruta):
        with open(ruta, "r", encoding="utf-8") as f:
            return json.load(f)
    return por_defecto


def guardar_json(ruta, datos):
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=2, ensure_ascii=False)


def enviar_telegram(mensaje):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    datos = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": mensaje,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    resp = requests.post(url, data=datos, timeout=15)
    if not resp.ok:
        print(f"Error enviando a Telegram: {resp.text}")


def generar_enlaces_booking(ciudad, fecha_ida, fecha_vuelta):
    base = (
        f"https://www.booking.com/searchresults.es.html"
        f"?ss={quote(ciudad)}&checkin={fecha_ida}&checkout={fecha_vuelta}"
        f"&group_adults=2&no_rooms=1"
    )
    economica = f"{base}&order=price&nflt=review_score%3D70"
    intermedia = f"{base}&order=review_score_and_price&nflt=class%3D3%3Bclass%3D4%3Breview_score%3D80"
    deluxe = f"{base}&order=bayesian_review_score&nflt=class%3D5%3Breview_score%3D80"
    return economica, intermedia, deluxe


def construir_html(chollos):
    tarjetas = []
    for c in chollos[:30]:
        consejo = CONSEJOS_DESTINO.get(
            c["destino"],
            f"Escapada directa de {c['dias']} días ideal para desconectar con equipaje de mano y explorar lo imprescindible de {c['destino']}."
        )
        tarjetas.append(f"""
        <article class="card" id="{html.escape(c['slug'])}">
            <div class="badge">{html.escape(c['origen'])} ✈️ {html.escape(c['destino'])} · {c['precio']} € i/v</div>
            <h2>Escapada a {html.escape(c['destino'])} desde {html.escape(c['origen'])} por {c['precio']} € ida y vuelta</h2>
            <p class="meta">📅 Del {html.escape(c['fecha_ida_es'])} al {html.escape(c['fecha_vuelta_es'])} ({c['dias']} días) · 🛫 Aerolínea: {html.escape(c['aerolinea'])} ({html.escape(c['escalas'])})</p>
            <p class="tip"><strong>💡 Consejo Maleta Lista:</strong> {html.escape(consejo)}</p>
            <div class="links">
                <a class="btn primary" href="{html.escape(c['enlace_vuelo'])}" target="_blank" rel="nofollow noopener">🔎 Ver vuelo ({c['precio']} €)</a>
                <a class="btn" href="{html.escape(c['hotel_eco'])}" target="_blank" rel="nofollow noopener">💸 Hotel Económico (7+)</a>
                <a class="btn" href="{html.escape(c['hotel_med'])}" target="_blank" rel="nofollow noopener">⭐ Hotel Intermedio (3-4★)</a>
                <a class="btn" href="{html.escape(c['hotel_lux'])}" target="_blank" rel="nofollow noopener">💎 Hotel Deluxe (5★)</a>
            </div>
        </article>
        """)

    contenido_cards = "\n".join(tarjetas) if tarjetas else "<p>Actualizando nuevas ofertas de vuelos y escapadas...</p>"

    pagina = f"""<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Maleta Lista | Chollos de Vuelos Baratos y Escapadas desde España</title>
    <meta name="description" content="Blog y radar diario de vuelos directos baratos y escapadas de fin de semana desde Madrid, Barcelona, Valencia, Málaga y Alicante.">
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; background: #f4f7fb; color: #1b263b; line-height: 1.6; }}
        header {{ background: #0d254c; color: #fff; padding: 2.5rem 1rem; text-align: center; }}
        header h1 {{ margin: 0 0 0.5rem; font-size: 2rem; }}
        header p {{ max-width: 650px; margin: 0 auto 1.2rem; color: #cbd5e1; }}
        .tg-btn {{ display: inline-block; background: #f26430; color: #fff; padding: 0.7rem 1.4rem; border-radius: 8px; text-decoration: none; font-weight: bold; }}
        main {{ max-width: 860px; margin: 2rem auto; padding: 0 1rem; }}
        .intro {{ background: #fff; padding: 1.5rem; border-radius: 12px; margin-bottom: 2rem; box-shadow: 0 2px 8px rgba(0,0,0,0.05); }}
        .card {{ background: #fff; padding: 1.5rem; border-radius: 12px; margin-bottom: 1.5rem; box-shadow: 0 2px 10px rgba(0,0,0,0.06); border-left: 5px solid #2b9eb3; }}
        .badge {{ display: inline-block; background: #e0f4f8; color: #0d254c; font-weight: bold; padding: 0.3rem 0.7rem; border-radius: 6px; font-size: 0.9rem; margin-bottom: 0.5rem; }}
        .card h2 {{ margin: 0.3rem 0; font-size: 1.3rem; }}
        .meta {{ color: #475569; font-size: 0.95rem; margin: 0.3rem 0 0.8rem; }}
        .tip {{ background: #f8fafc; padding: 0.8rem; border-radius: 8px; font-size: 0.95rem; }}
        .links {{ display: flex; flex-wrap: wrap; gap: 0.6rem; margin-top: 1rem; }}
        .btn {{ background: #eef2f6; color: #0d254c; text-decoration: none; padding: 0.55rem 0.9rem; border-radius: 7px; font-size: 0.9rem; font-weight: 600; }}
        .btn.primary {{ background: #0d254c; color: #fff; }}
        footer {{ text-align: center; padding: 2rem 1rem; color: #64748b; font-size: 0.85rem; }}
    </style>
</head>
<body>
    <header>
        <h1>🧳 Maleta Lista</h1>
        <p>Guías rápidas de escapada y radar diario de vuelos directos baratos desde Madrid, Barcelona, Valencia, Málaga y Alicante.</p>
        <a class="tg-btn" href="https://t.me/maleta_lista" target="_blank">📲 Únete gratis al canal de Telegram</a>
    </header>
    <main>
        <section class="intro">
            <h2>Cómo planificar una escapada de 3-4 días por menos de 120 €</h2>
            <p>Seleccionamos cada día combinaciones de vuelos directos ida y vuelta desde los principales aeropuertos españoles junto con tres niveles de alojamiento prefiltrados por puntuación (mínimo 7+ y 8+ en reseñas reales) para que reserves en minutos sin perder horas comparando.</p>
        </section>
        {contenido_cards}
    </main>
    <footer>
        <p>© {datetime.now().year} Maleta Lista · Blog de viajes y alertas de vuelos. Algunos enlaces de alojamiento y vuelos forman parte de programas de afiliados sin coste extra para el viajero.</p>
    </footer>
</body>
</html>"""

    with open("index.html", "w", encoding="utf-8") as f:
        f.write(pagina)


# ==========================================
# 4. MOTOR DEL RADAR
# ==========================================
def buscar_vuelos():
    url = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"
    historial = set(cargar_json(ARCHIVO_HISTORIAL, []))
    chollos_web = cargar_json(ARCHIVO_WEB, [])
    total_enviados = 0

    for origen in ORIGENES:
        params = {
            "origin": origen,
            "currency": "eur",
            "one_way": "false",
            "sorting": "price",
            "limit": 100,
            "token": TRAVELPAYOUTS_TOKEN,
        }

        if MAX_ESCALAS == 0:
            params["direct"] = "true"
        if FECHA_IDA_EXACTA:
            params["departure_at"] = FECHA_IDA_EXACTA
        if FECHA_VUELTA_EXACTA:
            params["return_at"] = FECHA_VUELTA_EXACTA

        resp = requests.get(url, params=params, timeout=20)
        if not resp.ok:
            print(f"Error en {origen}: {resp.status_code}")
            continue

        vuelos = resp.json().get("data", [])
        enviados_origen = 0

        for vuelo in vuelos:
            if enviados_origen >= MAX_ALERTAS_POR_ORIGEN:
                break

            precio = vuelo.get("price")
            ida_str = vuelo.get("departure_at")
            vuelta_str = vuelo.get("return_at")
            escalas_ida = vuelo.get("transfers", 0)
            escalas_vuelta = vuelo.get("return_transfers", 0)

            if not precio or not ida_str or not vuelta_str:
                continue
            if precio > PRESUPUESTO_MAX or escalas_ida > MAX_ESCALAS or escalas_vuelta > MAX_ESCALAS:
                continue

            fecha_ida = ida_str[:10]
            fecha_vuelta = vuelta_str[:10]
            dt_ida = datetime.strptime(fecha_ida, "%Y-%m-%d")
            dt_vuelta = datetime.strptime(fecha_vuelta, "%Y-%m-%d")
            dias = (dt_vuelta - dt_ida).days

            if FECHA_IDA_EXACTA and FECHA_VUELTA_EXACTA:
                if fecha_ida != FECHA_IDA_EXACTA or fecha_vuelta != FECHA_VUELTA_EXACTA:
                    continue
            elif not (DIAS_MIN <= dias <= DIAS_MAX):
                continue

            destino = vuelo.get("destination")
            id_vuelo = f"{origen}-{destino}-{fecha_ida}-{fecha_vuelta}-{precio}"
            if id_vuelo in historial:
                continue

            ida_sky = dt_ida.strftime("%y%m%d")
            vuelta_sky = dt_vuelta.strftime("%y%m%d")
            enlace_vuelo = f"https://www.skyscanner.es/transporte/vuelos/{origen.lower()}/{destino.lower()}/{ida_sky}/{vuelta_sky}/"

            ciudad_orig = nombre_ciudad(origen)
            ciudad_dest = nombre_ciudad(destino)
            hotel_eco, hotel_med, hotel_lux = generar_enlaces_booking(ciudad_dest, fecha_ida, fecha_vuelta)
            aerolinea = vuelo.get("airline", "N/A")
            texto_escalas = "Directo" if (escalas_ida == 0 and escalas_vuelta == 0) else f"Hasta {max(escalas_ida, escalas_vuelta)} escala(s)"
            slug = f"chollo-{origen.lower()}-{destino.lower()}-{fecha_ida}"

            chollos_web.insert(0, {
                "slug": slug,
                "origen": ciudad_orig,
                "destino": ciudad_dest,
                "precio": precio,
                "fecha_ida_es": dt_ida.strftime("%d/%m/%Y"),
                "fecha_vuelta_es": dt_vuelta.strftime("%d/%m/%Y"),
                "dias": dias,
                "aerolinea": aerolinea,
                "escalas": texto_escalas,
                "enlace_vuelo": enlace_vuelo,
                "hotel_eco": hotel_eco,
                "hotel_med": hotel_med,
                "hotel_lux": hotel_lux,
            })

            base_web = WEB_URL.rstrip("/")
            if base_web:
                url_ficha = f"{base_web}/#{slug}"
                bloque_enlaces = (
                    f"👉 <a href='{url_ficha}'><b>Ver ficha completa, vuelo y 3 opciones de hotel en la web</b></a>"
                )
            else:
                bloque_enlaces = (
                    f"🔎 <a href='{enlace_vuelo}'>Ver vuelo en Skyscanner</a>\n\n"
                    f"🏨 <b>Hoteles en {ciudad_dest} (estas fechas):</b>\n"
                    f"• 💸 <a href='{hotel_eco}'>Opción Económica</a> (más baratos, nota 7+)\n"
                    f"• ⭐ <a href='{hotel_med}'>Opción Intermedia</a> (3-4★, nota 8+)\n"
                    f"• 💎 <a href='{hotel_lux}'>Opción Deluxe</a> (5★, nota 8+)"
                )

            mensaje = (
                f"✈️ <b>¡Chollo detectado! {ciudad_orig} → {ciudad_dest}</b>\n\n"
                f"💶 <b>Vuelo aprox.:</b> {precio} € (ida y vuelta)\n"
                f"📅 <b>Fechas:</b> {dt_ida.strftime('%d/%m/%Y')} al {dt_vuelta.strftime('%d/%m/%Y')} ({dias} días)\n"
                f"🛫 <b>Aerolínea:</b> {aerolinea} ({texto_escalas})\n\n"
                f"{bloque_enlaces}"
            )

            enviar_telegram(mensaje)
            historial.add(id_vuelo)
            enviados_origen += 1
            total_enviados += 1
            time.sleep(1)

    guardar_json(ARCHIVO_HISTORIAL, list(historial))
    guardar_json(ARCHIVO_WEB, chollos_web[:50])
    construir_html(chollos_web[:50])
    print(f"Listo. Alertas nuevas: {total_enviados}")


if __name__ == "__main__":
    buscar_vuelos()
