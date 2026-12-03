import os
import json
import math
import urllib.request
import urllib.error
from datetime import datetime
from zoneinfo import ZoneInfo

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"].strip()
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"].strip()

FICHIER = "radar_state.json"

MODELES = {
    "A318": "Airbus A318",
    "A319": "Airbus A319",
    "A320": "Airbus A320",
    "A321": "Airbus A321",
    "A20N": "Airbus A320neo",
    "A21N": "Airbus A321neo",
    "A332": "Airbus A330-200",
    "A333": "Airbus A330-300",
    "A339": "Airbus A330neo",
    "A359": "Airbus A350-900",
    "A35K": "Airbus A350-1000",
    "A388": "Airbus A380",
    "A337": "Airbus Beluga XL",
    "A3ST": "Airbus Beluga ST",
    "B737": "Boeing 737-700",
    "B738": "Boeing 737-800",
    "B739": "Boeing 737-900",
    "B38M": "Boeing 737 MAX 8",
    "B39M": "Boeing 737 MAX 9",
    "B744": "Boeing 747-400",
    "B748": "Boeing 747-8",
    "B772": "Boeing 777-200",
    "B77W": "Boeing 777-300ER",
    "B788": "Boeing 787-8",
    "B789": "Boeing 787-9",
    "B78X": "Boeing 787-10",
    "E190": "Embraer 190",
    "E195": "Embraer 195",
    "AT76": "ATR 72-600"
}

COMPAGNIES = {
    "AFR": "Air France",
    "RYR": "Ryanair",
    "EZY": "easyJet",
    "EJU": "easyJet Europe",
    "TVF": "Transavia France",
    "TRA": "Transavia",
    "VLG": "Vueling",
    "VOE": "Volotea",
    "DLH": "Lufthansa",
    "BAW": "British Airways",
    "KLM": "KLM",
    "UAE": "Emirates",
    "QTR": "Qatar Airways",
    "TAP": "TAP Air Portugal",
    "IBE": "Iberia",
    "THY": "Turkish Airlines",
    "RAM": "Royal Air Maroc",
    "DAL": "Delta Air Lines",
    "AAL": "American Airlines",
    "UAL": "United Airlines",
    "SWR": "Swiss",
    "BEL": "Brussels Airlines",
    "TUI": "TUI",
    "BCS": "DHL",
    "FDX": "FedEx",
    "UPS": "UPS"
}


def telegram(method, data):
    url = f"https://api.telegram.org/bot{TOKEN}/{method}"

    request = urllib.request.Request(
        url,
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"}
    )

    with urllib.request.urlopen(request, timeout=15) as response:
        result = json.load(response)

    if not result.get("ok"):
        raise RuntimeError("Erreur Telegram")

    return result["result"]


def envoyer(message):
    telegram("sendMessage", {
        "chat_id": CHAT_ID,
        "text": message,
        "disable_web_page_preview": True
    })


def distance(lat1, lon1, lat2, lon2):
    a = (
        math.sin(math.radians(lat2 - lat1) / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )

    return 6371 * 2 * math.asin(math.sqrt(min(1, a)))


def charger():
    if os.path.exists(FICHIER):
        with open(FICHIER, "r") as f:
            return json.load(f)

    return {
        "position": None,
        "rayon": 5,
        "pause": False,
        "offset": 0,
        "avions": []
    }


def sauvegarder(config):
    with open(FICHIER, "w") as f:
        json.dump(config, f, indent=2)


def recuperer_avions(lat, lon, rayon):
    nm = math.ceil(rayon / 1.852) + 2

    urls = [
        f"https://api.adsb.lol/v2/point/{lat}/{lon}/{nm}",
        f"https://api.airplanes.live/v2/point/{lat}/{lon}/{nm}"
    ]

    for url in urls:
        try:
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "RadarAvions/1.0",
                    "Accept": "application/json"
                }
            )

            with urllib.request.urlopen(
                request, timeout=10
            ) as response:
                data = json.load(response)

            if isinstance(data.get("ac"), list):
                return data["ac"]

        except urllib.error.HTTPError as error:
            print("Erreur radar HTTP", error.code)

        except Exception as error:
            print("Erreur radar :", type(error).__name__)

    raise RuntimeError("Fournisseurs radar indisponibles")


def radar(config, manuel=False):
    if not config["position"]:
        if manuel:
            envoyer("📍 Envoie-moi ta localisation.")
        return

    if config["pause"] and not manuel:
        return

    lat = config["position"]["lat"]
    lon = config["position"]["lon"]
    rayon = config["rayon"]

    avions = recuperer_avions(lat, lon, rayon)

    anciens = set(config.get("avions", []))
    actuels = set()
    nombre = 0

    for avion in avions:
        identifiant = avion.get("hex")
        altitude = avion.get("alt_baro")
        alat = avion.get("lat")
        alon = avion.get("lon")

        if not identifiant:
            continue

        if not isinstance(altitude, (int, float)):
            continue

        if altitude <= 0:
            continue

        if alat is None or alon is None:
            continue

        if (avion.get("seen_pos") or 0) > 60:
            continue

        d = distance(lat, lon, alat, alon)

        if d > rayon:
            continue

        actuels.add(identifiant)
        nombre += 1

        if not manuel and identifiant in anciens:
            continue

        vol = (avion.get("flight") or "").strip()

        compagnie = COMPAGNIES.get(
            vol[:3], "Non renseignée"
        )

        modele = MODELES.get(
            avion.get("t"),
            avion.get("t") or "Inconnu"
        )

        vitesse = avion.get("gs")

        if isinstance(vitesse, (int, float)):
            vitesse = f"{round(vitesse * 1.852)} km/h"
        else:
            vitesse = "Inconnue"

        directions = [
            "Nord", "Nord-Est", "Est", "Sud-Est",
            "Sud", "Sud-Ouest", "Ouest", "Nord-Ouest"
        ]

        track = avion.get("track")

        if isinstance(track, (int, float)):
            direction = directions[round(track / 45) % 8]
        else:
            direction = "Inconnue"

        heure = datetime.now(
            ZoneInfo("Europe/Paris")
        ).strftime("%H:%M")

        envoyer(
            "✈️ AVION À PROXIMITÉ ✈️\n\n"
            f"🏢 Compagnie : {compagnie}\n"
            f"🛩 Modèle : {modele}\n"
            f"🔢 Vol : {vol or 'Inconnu'}\n"
            f"📋 Immatriculation : {avion.get('r') or 'Inconnue'}\n"
            f"📍 Distance : {d:.1f} km\n"
            f"📏 Altitude : {round(altitude * 0.3048)} m\n"
            f"💨 Vitesse : {vitesse}\n"
            f"🧭 Direction : {direction}\n"
            f"🕒 Heure : {heure}\n\n"
            f"🗺 https://globe.adsb.lol/?icao={identifiant}"
        )

    if manuel and nombre == 0:
        envoyer("🔍 Aucun avion détecté dans ton périmètre.")

    config["avions"] = sorted(actuels)

    print(f"Radar : {nombre} avion(s) détecté(s).")


def main():
    config = charger()

    updates = telegram("getUpdates", {
        "offset": config["offset"],
        "timeout": 0,
        "allowed_updates": ["message", "edited_message"]
    })

    recherche_manuelle = False

    for update in updates:
        config["offset"] = update["update_id"] + 1

        msg = update.get("message") or update.get("edited_message")

        if not msg:
            continue

        if str(msg["chat"]["id"]) != CHAT_ID:
            continue

        if "location" in msg:
            localisation = msg["location"]

            config["position"] = {
                "lat": localisation["latitude"],
                "lon": localisation["longitude"]
            }

            if "edited_message" not in update:
                config["avions"] = []

                envoyer(
                    "📍 Localisation enregistrée !\n"
                    f"Rayon : {config['rayon']} km."
                )

            continue

        texte = msg.get("text", "").strip()

        if texte in ["/start", "/help"]:
            envoyer(
                "✈️ Bienvenue sur ton radar personnel !\n\n"
                "/position - Modifier ta localisation\n"
                "/radar - Rechercher les avions\n"
                "/pause - Suspendre les alertes\n"
                "/resume - Réactiver les alertes\n"
                "/rayon 5 - Modifier le rayon\n"
                "/status - Voir les paramètres"
            )

        elif texte == "/position":
            envoyer(
                "📍 Appuie sur le trombone puis Localisation.\n"
                "Partage ta position ou ta localisation en direct."
            )

        elif texte == "/pause":
            config["pause"] = True
            envoyer("⏸ Alertes suspendues.")

        elif texte == "/resume":
            config["pause"] = False
            envoyer("▶️ Alertes réactivées.")

        elif texte.startswith("/rayon "):
            try:
                rayon = float(texte.split()[1])

                if 1 <= rayon <= 30:
                    config["rayon"] = rayon
                    config["avions"] = []
                    envoyer(f"📍 Nouveau rayon : {rayon} km.")
                else:
                    envoyer("Choisis un rayon entre 1 et 30 km.")

            except ValueError:
                envoyer("Exemple : /rayon 5")

        elif texte == "/status":
            position = (
                "Enregistrée" if config["position"]
                else "Non définie"
            )

            alertes = (
                "Désactivées" if config["pause"]
                else "Activées"
            )

            envoyer(
                "✈️ ÉTAT DU RADAR\n\n"
                f"📍 Position : {position}\n"
                f"📏 Rayon : {config['rayon']} km\n"
                f"🔔 Alertes : {alertes}\n"
                "⏱ Vérification programmée : 5 minutes"
            )

        elif texte == "/radar":
            recherche_manuelle = True

    sauvegarder(config)

    try:
        radar(config, manuel=recherche_manuelle)

    except Exception as error:
        print("Erreur radar :", type(error).__name__)

        if recherche_manuelle:
            envoyer("⚠️ Radar temporairement indisponible.")

    finally:
        sauvegarder(config)


if __name__ == "__main__":
    main()
