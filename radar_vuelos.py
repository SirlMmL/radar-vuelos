import json
import os
import time
from datetime import datetime
from urllib.parse import quote
import requests

# ==========================================
# 1. TUS CLAVES (Leídas de GitHub Secrets)
# ==========================================
TRAVELPAYOUTS_TOKEN = os.environ["TRAVELPAYOUTS_TOKEN"]
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

# ==========================================
# 2. TUS REGLAS DE BÚSQUEDA
# ==========================================
ORIGENES = ["MAD", "BCN", "VLC", "AGP", "ALC"]  # Madrid, Barcelona, Valencia, Málaga, Alicante
PRESUPUESTO_MAX = 120       # Precio máximo en euros (ida y vuelta)
MAX_ESCALAS = 0             # 0 = solo directos, 1 = hasta 1 escala
MAX_ALERTAS_POR_ORIGEN = 3  # Máximo de chollos nuevos por aeropuerto en cada ejecución

DIAS_MIN = 3
DIAS_MAX = 4

FECHA_IDA_EXACTA = ""      # Ejemplo: "2027-02-12" (o "" para flexible)
FECHA_VUELTA_EXACTA = ""   # Ejemplo: "2027-02-15" (o "" para flexible)

ARCHIVO_HISTORIAL = "vuelos_enviados.json"

# Diccionario de códigos IATA frecuentes a nombres de ciudad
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


# ==========================================
# 3. FUNCIONES DEL RADAR
# ==========================================
def nombre_ciudad(codigo):
    return CIUDADES.get(codigo, codigo)


def cargar_historial():
    if os.path.exists(ARCHIVO_HISTORIAL):
        with open(ARCHIVO_HISTORIAL, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()


def guardar_historial(historial):
    with open(ARCHIVO_HISTORIAL, "w", encoding="utf-8") as f:
        json.dump(list(historial), f, indent=2)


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
    # Económica: Más baratos con nota 7+
    economica = f"{base}&order=price&nflt=review_score%3D70"
    # Intermedia: 3 y 4 estrellas con nota 8+, mejor calidad-precio
    intermedia = f"{base}&order=review_score_and_price&nflt=class%3D3%3Bclass%3D4%3Breview_score%3D80"
    # Deluxe: 5 estrellas con nota 8+, mejores valorados
    deluxe = f"{base}&order=bayesian_review_score&nflt=class%3D5%3Breview_score%3D80"
    return economica, intermedia, deluxe


def buscar_vuelos():
    url = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"
    historial = cargar_historial()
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

        print(f"Buscando vuelos desde {nombre_ciudad(origen)} ({origen})...")
        resp = requests.get(url, params=params, timeout=20)

        if not resp.ok:
            print(f"Error al consultar Travelpayouts para {origen} ({resp.status_code}): {resp.text}")
            continue

        vuelos = resp.json().get("data", [])
        print(f"Vuelos recibidos desde {origen}: {len(vuelos)}")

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

            if precio > PRESUPUESTO_MAX:
                continue
            if escalas_ida > MAX_ESCALAS or escalas_vuelta > MAX_ESCALAS:
                continue

            fecha_ida = ida_str[:10]
            fecha_vuelta = vuelta_str[:10]
            dt_ida = datetime.strptime(fecha_ida, "%Y-%m-%d")
            dt_vuelta = datetime.strptime(fecha_vuelta, "%Y-%m-%d")
            dias = (dt_vuelta - dt_ida).days

            if FECHA_IDA_EXACTA and FECHA_VUELTA_EXACTA:
                if fecha_ida != FECHA_IDA_EXACTA or fecha_vuelta != FECHA_VUELTA_EXACTA:
                    continue
            else:
                if not (DIAS_MIN <= dias <= DIAS_MAX):
                    continue

            destino = vuelo.get("destination")
            id_vuelo = f"{origen}-{destino}-{fecha_ida}-{fecha_vuelta}-{precio}"
            if id_vuelo in historial:
                continue

            # Enlaces en español y euros (Skyscanner + 3 opciones Booking)
            ida_sky = dt_ida.strftime("%y%m%d")
            vuelta_sky = dt_vuelta.strftime("%y%m%d")
            enlace_vuelo = f"https://www.skyscanner.es/transporte/vuelos/{origen.lower()}/{destino.lower()}/{ida_sky}/{vuelta_sky}/"

            ciudad_dest = nombre_ciudad(destino)
            hotel_eco, hotel_med, hotel_lux = generar_enlaces_booking(ciudad_dest, fecha_ida, fecha_vuelta)

            aerolinea = vuelo.get("airline", "N/A")
            texto_escalas = "Directo" if (escalas_ida == 0 and escalas_vuelta == 0) else f"Hasta {max(escalas_ida, escalas_vuelta)} escala(s)"

            mensaje = (
                f"✈️ <b>¡Chollo detectado! {nombre_ciudad(origen)} → {ciudad_dest}</b>\n\n"
                f"💶 <b>Vuelo aprox.:</b> {precio} € (ida y vuelta)\n"
                f"📅 <b>Fechas:</b> {dt_ida.strftime('%d/%m/%Y')} al {dt_vuelta.strftime('%d/%m/%Y')} ({dias} días)\n"
                f"🛫 <b>Aerolínea:</b> {aerolinea} ({texto_escalas})\n\n"
                f"🔎 <a href='{enlace_vuelo}'>Ver vuelo en Skyscanner</a>\n\n"
                f"🏨 <b>Hoteles en {ciudad_dest} (estas fechas):</b>\n"
                f"• 💸 <a href='{hotel_eco}'>Opción Económica</a> (más baratos, nota 7+)\n"
                f"• ⭐ <a href='{hotel_med}'>Opción Intermedia</a> (3-4★, nota 8+)\n"
                f"• 💎 <a href='{hotel_lux}'>Opción Deluxe</a> (5★, nota 8+)"
            )

            enviar_telegram(mensaje)
            historial.add(id_vuelo)
            enviados_origen += 1
            total_enviados += 1
            time.sleep(1)

    guardar_historial(historial)
    print(f"Listo. Total de alertas nuevas enviadas a Telegram: {total_enviados}")


if __name__ == "__main__":
    buscar_vuelos()
