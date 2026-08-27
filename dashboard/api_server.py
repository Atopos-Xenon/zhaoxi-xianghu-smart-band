import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, request


BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = BASE_DIR / "bracelet_data.db"
DEVICE_TOKEN = os.environ.get("DEVICE_TOKEN", "zhaoxi-demo-token")
SEQUENCE_RESET_AFTER_SECONDS = int(
    os.environ.get("SEQUENCE_RESET_AFTER_SECONDS", "30")
)

# The bracelet has no GPS, so the server supplies its registered location.
DEFAULT_LATITUDE = 39.9042
DEFAULT_LONGITUDE = 116.4074

app = Flask(__name__)


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sequence_reset_allowed(existing, sequence, received_at):
    """Allow a restarted bracelet to begin a new in-memory sequence."""
    if existing is None or sequence >= existing["sequence"]:
        return False

    try:
        previous_update = datetime.fromisoformat(existing["last_update"])
        current_update = datetime.fromisoformat(received_at)
    except (TypeError, ValueError):
        return False

    offline_seconds = (current_update - previous_update).total_seconds()
    return offline_seconds >= SEQUENCE_RESET_AFTER_SECONDS


def get_connection():
    connection = sqlite3.connect(DATABASE_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def init_database():
    with get_connection() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS devices (
                device_id TEXT PRIMARY KEY,
                heart_rate INTEGER NOT NULL DEFAULT 0,
                acceleration REAL NOT NULL DEFAULT 0,
                alert_type TEXT NOT NULL DEFAULT 'none',
                sequence INTEGER NOT NULL DEFAULT 0,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                last_update TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                heart_rate INTEGER NOT NULL,
                acceleration REAL NOT NULL,
                alert_type TEXT NOT NULL,
                sequence INTEGER NOT NULL,
                received_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                alert_type TEXT NOT NULL,
                heart_rate INTEGER NOT NULL,
                acceleration REAL NOT NULL,
                received_at TEXT NOT NULL,
                resolved INTEGER NOT NULL DEFAULT 0
            );
            """
        )


def parse_report(payload):
    if not isinstance(payload, dict):
        raise ValueError("请求内容必须是 JSON 对象")

    device_id = str(payload.get("device_id", "")).strip()
    if not device_id or len(device_id) > 64:
        raise ValueError("device_id 缺失或过长")

    try:
        heart_rate = int(payload.get("heart_rate", 0))
        acceleration = float(payload.get("acceleration", 0))
        sequence = int(payload.get("sequence", 0))
    except (TypeError, ValueError) as exc:
        raise ValueError("心率、加速度或序号格式错误") from exc

    if not 0 <= heart_rate <= 255:
        raise ValueError("heart_rate 必须在 0 到 255 之间")
    if not 0 <= acceleration <= 100:
        raise ValueError("acceleration 必须在 0 到 100 之间")
    if sequence < 0:
        raise ValueError("sequence 不能小于 0")

    alert_type = str(payload.get("alert_type", "none")).strip().lower()
    allowed_alerts = {"none", "sos", "fall", "high_heart_rate", "low_heart_rate"}
    if alert_type not in allowed_alerts:
        raise ValueError("alert_type 不受支持")

    return device_id, heart_rate, acceleration, alert_type, sequence


@app.after_request
def add_cors_headers(response):
    # Useful for the local WeChat developer-tool test.
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Device-Token"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


@app.route("/api/v1/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "time": utc_now()})


@app.route("/api/v1/device/report", methods=["POST", "OPTIONS"])
def receive_report():
    if request.method == "OPTIONS":
        return "", 204

    if request.headers.get("X-Device-Token") != DEVICE_TOKEN:
        return jsonify({"status": "error", "message": "设备令牌错误"}), 401

    try:
        report = parse_report(request.get_json(silent=True))
    except ValueError as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400

    device_id, heart_rate, acceleration, alert_type, sequence = report
    received_at = utc_now()
    sequence_reset = False

    with get_connection() as connection:
        existing = connection.execute(
            "SELECT sequence, last_update FROM devices WHERE device_id = ?",
            (device_id,),
        ).fetchone()

        # Ignore a delayed duplicate, but still acknowledge it so the bracelet
        # does not keep retrying the same report.
        if existing is not None and sequence <= existing["sequence"]:
            sequence_reset = sequence_reset_allowed(existing, sequence, received_at)
            if not sequence_reset:
                return jsonify({"status": "success", "duplicate": True})

        connection.execute(
            """
            INSERT INTO devices (
                device_id, heart_rate, acceleration, alert_type, sequence,
                latitude, longitude, last_update
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(device_id) DO UPDATE SET
                heart_rate = excluded.heart_rate,
                acceleration = excluded.acceleration,
                alert_type = excluded.alert_type,
                sequence = excluded.sequence,
                last_update = excluded.last_update
            """,
            (
                device_id, heart_rate, acceleration, alert_type, sequence,
                DEFAULT_LATITUDE, DEFAULT_LONGITUDE, received_at,
            ),
        )
        connection.execute(
            """
            INSERT INTO readings (
                device_id, heart_rate, acceleration, alert_type, sequence, received_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (device_id, heart_rate, acceleration, alert_type, sequence, received_at),
        )
        if alert_type != "none":
            connection.execute(
                """
                INSERT INTO alerts (
                    device_id, alert_type, heart_rate, acceleration, received_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (device_id, alert_type, heart_rate, acceleration, received_at),
            )

    print(
        f"收到 {device_id}: heart_rate={heart_rate}, "
        f"acceleration={acceleration}, alert={alert_type}, sequence={sequence}"
    )
    return jsonify({
        "status": "success",
        "received_at": received_at,
        "sequence_reset": sequence_reset,
    })


@app.route("/api/v1/devices/latest", methods=["GET"])
def latest_devices():
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT * FROM devices ORDER BY last_update DESC"
        ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.route("/api/v1/devices/<device_id>/history", methods=["GET"])
def device_history(device_id):
    limit = min(max(request.args.get("limit", 100, type=int), 1), 1000)
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT * FROM readings
            WHERE device_id = ?
            ORDER BY id DESC LIMIT ?
            """,
            (device_id, limit),
        ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.route("/api/v1/alerts", methods=["GET"])
def list_alerts():
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT * FROM alerts ORDER BY id DESC LIMIT 200"
        ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.route("/api/v1/alerts/<int:alert_id>/resolve", methods=["POST"])
def resolve_alert(alert_id):
    with get_connection() as connection:
        result = connection.execute(
            "UPDATE alerts SET resolved = 1 WHERE id = ?", (alert_id,)
        )
    if result.rowcount == 0:
        return jsonify({"status": "error", "message": "报警不存在"}), 404
    return jsonify({"status": "success"})


init_database()

if __name__ == "__main__":
    print("数据服务已启动：http://0.0.0.0:5000")
    print("健康检查：http://电脑IP:5000/api/v1/health")
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
