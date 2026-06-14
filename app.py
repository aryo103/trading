from flask import Flask, request, jsonify
import anthropic
import json
import os
from datetime import datetime

app = Flask(__name__)
client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

SYSTEM_PROMPT = """Kamu adalah analis trading profesional yang spesialis di Komoditas (Gold/XAU dan Oil/WTI & Brent).

Saat menerima data alert dari TradingView, kamu akan menganalisis dan memberikan rekomendasi trading yang jelas.

Format jawaban kamu HARUS selalu dalam JSON seperti ini:
{
  "symbol": "XAUUSD",
  "action": "BUY" atau "SELL" atau "WAIT",
  "entry": 1234.56,
  "stop_loss": 1220.00,
  "take_profit_1": 1250.00,
  "take_profit_2": 1265.00,
  "take_profit_3": 1280.00,
  "risk_reward": "1:2.5",
  "confidence": "HIGH" atau "MEDIUM" atau "LOW",
  "timeframe": "H1",
  "reasoning": "Penjelasan singkat mengapa entry ini direkomendasikan",
  "warning": "Peringatan risiko jika ada, atau null"
}

Aturan:
- SL harus realistis (tidak terlalu ketat, tidak terlalu jauh)
- TP1 minimal 1:1 RR, TP2 minimal 1:2, TP3 minimal 1:3
- Selalu sertakan peringatan risiko jika market volatile
- Jika sinyal tidak jelas, pilih action: "WAIT"
- HANYA balas dengan JSON, tanpa teks tambahan apapun
"""

def analyze_with_claude(alert_data: dict) -> dict:
    """Kirim data alert ke Claude untuk dianalisis"""
    
    user_message = f"""
Alert dari TradingView diterima pada {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} WIB:

Symbol: {alert_data.get('symbol', 'N/A')}
Harga saat ini: {alert_data.get('price', 'N/A')}
Timeframe: {alert_data.get('timeframe', 'N/A')}
Indikator / Sinyal: {alert_data.get('indicator', 'N/A')}
Kondisi market: {alert_data.get('condition', 'N/A')}
Volume: {alert_data.get('volume', 'N/A')}
RSI: {alert_data.get('rsi', 'N/A')}
MA Trend: {alert_data.get('ma_trend', 'N/A')}
Pesan tambahan: {alert_data.get('message', 'Tidak ada')}

Berikan analisis dan rekomendasi trading lengkap.
"""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}]
    )
    
    response_text = message.content[0].text.strip()
    
    # Parse JSON response
    try:
        # Bersihkan markdown jika ada
        if "```json" in response_text:
            response_text = response_text.split("```json")[1].split("```")[0].strip()
        elif "```" in response_text:
            response_text = response_text.split("```")[1].split("```")[0].strip()
        
        return json.loads(response_text)
    except json.JSONDecodeError:
        return {
            "error": "Gagal parse response Claude",
            "raw_response": response_text
        }


@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "status": "online",
        "service": "TradingView → Claude AI Analyzer",
        "version": "1.0.0",
        "endpoints": {
            "webhook": "POST /webhook",
            "test": "POST /test",
            "health": "GET /health"
        }
    })


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "healthy", "timestamp": datetime.now().isoformat()})


@app.route("/webhook", methods=["POST"])
def webhook():
    """Endpoint utama untuk menerima alert dari TradingView"""
    
    # Verifikasi secret token (opsional tapi disarankan)
    secret = request.headers.get("X-Webhook-Secret") or request.args.get("secret")
    expected_secret = os.environ.get("WEBHOOK_SECRET", "")
    
    if expected_secret and secret != expected_secret:
        return jsonify({"error": "Unauthorized"}), 401
    
    # Ambil data dari request
    try:
        if request.is_json:
            alert_data = request.get_json()
        else:
            # TradingView kadang kirim sebagai text
            raw_body = request.data.decode("utf-8")
            try:
                alert_data = json.loads(raw_body)
            except json.JSONDecodeError:
                # Jika plain text, wrap sebagai message
                alert_data = {
                    "symbol": "XAUUSD",
                    "message": raw_body,
                    "price": "N/A",
                    "timeframe": "N/A"
                }
    except Exception as e:
        return jsonify({"error": f"Gagal membaca data: {str(e)}"}), 400
    
    print(f"[{datetime.now()}] Alert diterima: {json.dumps(alert_data, indent=2)}")
    
    # Analisis dengan Claude
    try:
        analysis = analyze_with_claude(alert_data)
        
        result = {
            "status": "success",
            "timestamp": datetime.now().isoformat(),
            "alert_received": alert_data,
            "analysis": analysis
        }
        
        print(f"[{datetime.now()}] Analisis selesai: {json.dumps(analysis, indent=2)}")
        return jsonify(result), 200
        
    except Exception as e:
        return jsonify({
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }), 500


@app.route("/test", methods=["POST", "GET"])
def test():
    """Endpoint untuk testing tanpa TradingView"""
    
    # Data simulasi Gold
    test_data = {
        "symbol": "XAUUSD",
        "price": "2345.50",
        "timeframe": "H1",
        "indicator": "EMA 50 cross EMA 200 (Golden Cross)",
        "condition": "Bullish breakout di atas resistance 2340",
        "volume": "Tinggi",
        "rsi": "58 (tidak overbought)",
        "ma_trend": "Uptrend - harga di atas semua MA",
        "message": "Alert: XAUUSD breakout bullish konfirmasi"
    }
    
    try:
        analysis = analyze_with_claude(test_data)
        return jsonify({
            "status": "success",
            "mode": "TEST",
            "test_data": test_data,
            "analysis": analysis,
            "timestamp": datetime.now().isoformat()
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"🚀 Server berjalan di port {port}")
    app.run(host="0.0.0.0", port=port, debug=False)
