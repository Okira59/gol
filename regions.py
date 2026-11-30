"""Kıta filtresi: sadece Avrupa (UEFA ülkeleri), Kuzey/Orta/Güney Amerika ve Avustralya/Okyanusya ligleri.
Afrika ve Asya ligleri, kıtası belli olmayan uluslararası hazırlık maçları dahil edilmez.
iddaa lig adları Türkçe ülke adıyla başlar (ör. "İspanya Segunda RFEF")."""
import unicodedata

EUROPE = [
    "Almanya", "Andorra", "Arnavutluk", "Albania", "Avusturya", "Azerbaycan", "Belarus", "Belçika", "Bosna",
    "Bulgaristan", "Çekya", "Danimarka", "Ermenistan", "Estonya", "Faroe", "Finlandiya", "Fransa", "Galler",
    "Gürcistan", "Hırvatistan", "Hollanda", "İngiltere", "England", "İrlanda", "İskoçya", "İspanya", "İsrail",
    "İsveç", "İsviçre", "İtalya", "İzlanda", "Kazakistan", "Karadağ", "Montenegro", "Kosova", "Kosovo",
    "Kuzey İrlanda", "Kuzey Makedonya", "North Macedonia", "Kıbrıs", "Letonya", "Lihtenştayn", "Litvanya",
    "Lüksemburg", "Macaristan", "Malta", "Moldova", "Norveç", "Polonya", "Portekiz", "Romanya", "Rusya",
    "San Marino", "Sırbistan", "Slovakya", "Slovenya", "Türkiye", "Ukrayna", "Yunanistan", "Cebelitarık",
]
AMERICAS = [
    "ABD", "Kanada", "Meksika", "Guatemala", "Honduras", "El Salvador", "Nikaragua", "Kosta Rika", "Panama",
    "Jamaika", "Haiti", "Trinidad", "Dominik", "Küba", "Porto Riko", "Belize", "Brezilya", "Arjantin", "Uruguay",
    "Paraguay", "Şili", "Bolivya", "Peru", "Ekvador", "Kolombiya", "Venezuela", "Surinam", "Guyana",
]
OCEANIA = ["Avustralya", "Yeni Zelanda", "Fiji", "Papua", "Tahiti", "Vanuatu"]
# kıta konfederasyonu / turnuvası adıyla başlayan uluslararası ligler
INTL = ["UEFA", "U19 UEFA", "U19 Avr.", "U21 Euro", "U17 Avr.", "Avrupa", "Dünya Kup.Ele.Kd.,UEFA",
        "CONCACAF", "CONMEBOL", "Copa", "Orta Amerika", "Güney Amerika", "OFC"]
# Asya / Afrika olup adı yukarıdakilerle karışabilenler
BLOCK = ["Güney Afrika", "Güney Kore", "Kuzey Kore", "AFC", "CAF"]


def _n(s):
    return unicodedata.normalize("NFC", s or "").strip().casefold()


_ALLOW = sorted({_n(x) for x in EUROPE + AMERICAS + OCEANIA + INTL}, key=len, reverse=True)
_BLOCK = [_n(x) for x in BLOCK]


def allowed(lg):
    """iddaa lig adı izin verilen kıtalardan mı?"""
    n = _n(lg)
    if any(n.startswith(b) for b in _BLOCK):
        return False
    return any(n.startswith(a + " ") or n.startswith(a + ",") or n == a for a in _ALLOW)


# Flashscore lig yolu (ülke/lig) için Asya / Afrika ülkeleri
FS_BLOCK = {"japan", "south-korea", "china", "saudi-arabia", "qatar", "uae", "iran", "india", "thailand",
            "egypt", "morocco", "algeria", "tunisia", "south-africa", "nigeria", "asia", "africa"}


def fs_allowed(path):
    return bool(path) and path.split("/")[0] not in FS_BLOCK
