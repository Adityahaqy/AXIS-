from flask import Flask, request, jsonify, send_from_directory
from pathlib import Path
from contextlib import contextmanager
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "plant_disease_history.db"
app = Flask(__name__, static_folder=None)


@contextmanager
def get_db():
    """Buka koneksi SQLite dan selalu tutup setelah transaksi selesai."""
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 30000")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Membuat tabel bila belum ada; tidak menghapus atau menimpa data lama."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_db() as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS detection_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                disease TEXT NOT NULL,
                confidence REAL NOT NULL,
                distance_m REAL NOT NULL,
                robot_timestamp TEXT,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_history_created_at
            ON detection_history(created_at DESC, id DESC)
        """)


def row_to_dict(row):
    return {key: row[key] for key in row.keys()}


@app.get("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


@app.get("/<path:filename>")
def static_files(filename):
    return send_from_directory(BASE_DIR, filename)


@app.get("/api/history")
def list_history():
    # Ambil riwayat terbaru terlebih dahulu. Baris lama tetap tersimpan di SQLite.
    limit = request.args.get("limit", default=10000, type=int)
    limit = max(1, min(limit or 10000, 10000))
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, disease, confidence, distance_m, robot_timestamp, created_at
            FROM detection_history
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (limit,)
        ).fetchall()
    return jsonify([row_to_dict(row) for row in rows])


@app.post("/api/history")
def create_history():
    data = request.get_json(silent=True) or {}
    disease = str(data.get("disease", "")).strip()
    if not disease:
        return jsonify({"error": "disease wajib diisi"}), 400

    try:
        confidence = float(data.get("confidence"))
        distance_m = float(data.get("distance_m"))
    except (TypeError, ValueError):
        return jsonify({"error": "confidence dan distance_m harus berupa angka"}), 400

    if not 0 <= confidence <= 1:
        return jsonify({"error": "confidence harus berada pada rentang 0 sampai 1"}), 400
    if distance_m < 0:
        return jsonify({"error": "distance_m tidak boleh negatif"}), 400

    # Waktu penyimpanan diambil dari komputer/laptop server dalam zona WIB.
    created_at = datetime.now(ZoneInfo("Asia/Jakarta")).isoformat(timespec="seconds")
    robot_timestamp = data.get("robot_timestamp")

    try:
        with get_db() as conn:
            cursor = conn.execute(
                """
                INSERT INTO detection_history
                    (disease, confidence, distance_m, robot_timestamp, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (disease, confidence, distance_m, robot_timestamp, created_at)
            )
            row = conn.execute(
                """
                SELECT id, disease, confidence, distance_m, robot_timestamp, created_at
                FROM detection_history
                WHERE id = ?
                """,
                (cursor.lastrowid,)
            ).fetchone()
        return jsonify(row_to_dict(row)), 201
    except sqlite3.Error as exc:
        app.logger.exception("Gagal menyimpan riwayat deteksi ke SQLite")
        return jsonify({"error": "Gagal menyimpan ke database", "detail": str(exc)}), 500


@app.get("/api/health")
def health():
    with get_db() as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM detection_history"
        ).fetchone()[0]
    return jsonify({
        "status": "ok",
        "database": DB_PATH.name,
        "records": count
    })


# Inisialisasi saat modul dimuat, termasuk ketika dijalankan memakai flask run.
# CREATE TABLE IF NOT EXISTS menjaga seluruh data yang sudah tersimpan.
init_db()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
