import os
import time

from openai import OpenAI
from flask import Flask, render_template, request, jsonify

app = Flask(__name__)

# ESP32'nin sunucuya veri gönderirken kullanacağı gizli anahtar.
# Kendi şifrenle değiştir (ESP32 kodundaki ile aynı olmalı).
CIHAZ_ANAHTARI = os.environ.get("CIHAZ_ANAHTARI", "degistir-beni")

# Ücretsiz yapay zeka: Groq (OpenAI uyumlu). Anahtar GROQ_API_KEY ortam değişkeninden okunur.
# Başka sağlayıcıya geçmek için sadece base_url ve MODEL değişir.
istemci = OpenAI(
    api_key=os.environ.get("GROQ_API_KEY", "yok"),
    base_url="https://api.groq.com/openai/v1",
)
MODEL = "llama-3.3-70b-versatile"

# En son gelen konumu bellekte tutuyoruz (basit başlangıç çözümü)
son_konum = {"enlem": None, "boylam": None, "hiz": None, "zaman": None}


@app.after_request
def cors_ekle(cevap):
    # canli-gps.html dosyası çift tıklayıp açıldığında sunucuya erişebilsin diye
    cevap.headers["Access-Control-Allow-Origin"] = "*"
    cevap.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Anahtar"
    cevap.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return cevap


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/gonder")
def gonder():
    """Telefondan konum göndermek için sayfa (şifre ister)."""
    return render_template("gonder.html")


@app.route("/api/konum", methods=["POST"])
def konum_al():
    """ESP32 buraya konum gönderir."""
    if request.headers.get("X-Anahtar") != CIHAZ_ANAHTARI:
        return jsonify({"hata": "yetkisiz"}), 401

    veri = request.get_json(silent=True) or {}
    if "enlem" not in veri or "boylam" not in veri:
        return jsonify({"hata": "enlem ve boylam gerekli"}), 400

    son_konum["enlem"] = float(veri["enlem"])
    son_konum["boylam"] = float(veri["boylam"])
    son_konum["hiz"] = veri.get("hiz")
    son_konum["zaman"] = time.time()
    return jsonify({"durum": "ok"})


@app.route("/api/son-konum")
def son_konum_ver():
    """Web sayfası buradan son konumu çeker."""
    cevap = dict(son_konum)
    if cevap["zaman"]:
        cevap["saniye_once"] = int(time.time() - cevap["zaman"])
    return jsonify(cevap)


@app.route("/api/sohbet", methods=["POST"])
def sohbet():
    """Kullanıcının sorusunu yapay zekaya sorar, güncel konumu bağlam olarak verir."""
    mesaj = (request.get_json(silent=True) or {}).get("mesaj", "").strip()
    if not mesaj:
        return jsonify({"cevap": "Bir şey yazmadın."})

    if son_konum["enlem"] is None:
        konum_metni = "Cihazdan henüz konum verisi gelmedi."
    else:
        saniye = int(time.time() - son_konum["zaman"])
        konum_metni = (
            f"Cihazın son konumu: enlem {son_konum['enlem']}, "
            f"boylam {son_konum['boylam']}, hız: {son_konum['hiz']} km/s. "
            f"Bu veri {saniye} saniye önce geldi."
        )

    # API anahtarı yoksa yapay zeka kullanma, konum bilgisini direkt söyle
    if not os.environ.get("GROQ_API_KEY"):
        return jsonify({"cevap": konum_metni})

    sistem = (
        "Sen bir GPS takip sitesinin yardımcı asistanısın. "
        "Kullanıcıya Türkçe, kısa ve net cevap ver. "
        "Sadece aşağıdaki konum verisine dayan, bilmediğin şeyi uydurma. "
        "Veri eskiyse bunu söyle.\n\n" + konum_metni
    )

    try:
        yanit = istemci.chat.completions.create(
            model=MODEL,
            max_tokens=500,
            messages=[
                {"role": "system", "content": sistem},
                {"role": "user", "content": mesaj},
            ],
        )
        return jsonify({"cevap": yanit.choices[0].message.content})
    except Exception as e:
        print("Yapay zeka hatası:", e)
        return jsonify({"cevap": "Şu an cevap veremiyorum, biraz sonra dene."}), 500


if __name__ == "__main__":
    from waitress import serve
    serve(app, host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
