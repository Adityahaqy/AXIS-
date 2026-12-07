import json
import math
import threading
import time
import traceback

import paho.mqtt.client as mqtt


# =========================================================
# MQTT CONFIG
# =========================================================

# Mosquitto berjalan di Raspberry Pi yang sama dengan AXIS
MQTT_HOST = "localhost"

# WebSocket Mosquitto
MQTT_PORT = 9001

# =========================================================
# TOPIC
# =========================================================

# Untuk:
#   - event start
#   - hasil akhir mission
MQTT_TOPIC_MISSION = "plant/mission"

# Untuk:
#   - idle
#   - running
#   - offline
#   - heartbeat
MQTT_TOPIC_STATUS = "plant/status"

# Perintah kontrol dari dashboard web
MQTT_TOPIC_CONTROL = "plant/robot/control"

# Harus unik di broker
MQTT_CLIENT_ID = "AXIS"

# Heartbeat setiap 2 detik
HEARTBEAT_SEC = 2


# =========================================================
# HELPER
# =========================================================

def _to_float(value, default=None):
    """
    Konversi value ke float.

    None / kosong / NaN / Infinity
    akan menjadi default.
    """

    try:
        number = float(value)

        if math.isfinite(number):
            return number

        return default

    except (TypeError, ValueError):
        return default


def _to_int(value, default=0):
    """
    Konversi value ke integer.
    """

    try:
        return int(value)

    except (TypeError, ValueError):
        return default


def _json_safe(obj):
    """
    Mengubah NaN / Infinity menjadi None
    agar JSON valid.
    """

    if isinstance(obj, float):

        if not math.isfinite(obj):
            return None

        return obj

    if isinstance(obj, dict):

        return {
            key: _json_safe(value)
            for key, value in obj.items()
        }

    if isinstance(obj, (list, tuple)):

        return [
            _json_safe(value)
            for value in obj
        ]

    return obj


def _json_default(obj):
    """
    Dipanggil json.dumps untuk tipe yang tidak dikenal
    (mis. numpy.float32 / numpy.int64 dari detector/encoder).
    Tanpa ini publish gagal diam-diam dan hasil misi tidak terkirim.
    """

    if hasattr(obj, "item"):

        try:

            value = obj.item()

            if isinstance(value, float) and not math.isfinite(value):
                return None

            return value

        except Exception:
            pass

    if hasattr(obj, "tolist"):

        try:
            return obj.tolist()
        except Exception:
            pass

    return str(obj)


# =========================================================
# AXIS MQTT
# =========================================================

class AXISMQTT:

    def __init__(self):

        # =================================================
        # PAHO MQTT CLIENT
        # =================================================

        try:

            # Paho MQTT 2.x
            self.client = mqtt.Client(
                callback_api_version=mqtt.CallbackAPIVersion.VERSION1,
                client_id=MQTT_CLIENT_ID,
                transport="websockets"
            )

        except (AttributeError, TypeError):

            # Paho MQTT 1.x
            self.client = mqtt.Client(
                client_id=MQTT_CLIENT_ID,
                transport="websockets"
            )

        # =================================================
        # STATUS
        # =================================================

        self.connected = False

        self.mission_running = False

        # Perintah dari callback MQTT dibaca aman oleh main loop
        self._control_lock = threading.Lock()
        self._pending_control = None

        self.distance_m = 0.0

        self.detection_count = 0

        # =================================================
        # HEARTBEAT THREAD
        # =================================================

        self._stop_heartbeat = threading.Event()

        self._heartbeat_thread = None

        # =================================================
        # LAST WILL
        # =================================================

        # Jika AXIS mati mendadak / koneksi putus,
        # broker akan mengirim status offline.
        self.client.will_set(
            MQTT_TOPIC_STATUS,
            json.dumps({
                "state": "offline"
            }),
            qos=1,
            retain=True
        )

        # =================================================
        # CALLBACK
        # =================================================

        self.client.on_connect = self.on_connect

        self.client.on_disconnect = self.on_disconnect
        self.client.on_message = self.on_message

        # =================================================
        # AUTO RECONNECT
        # =================================================

        self.client.reconnect_delay_set(
            min_delay=1,
            max_delay=10
        )


    # =====================================================
    # CALLBACK CONNECT
    # =====================================================

    def on_connect(self, client, userdata, flags, rc):

        if rc == 0:

            self.connected = True

            print()
            print("========================================")
            print("[MQTT] CONNECTED")
            print("========================================")
            print("Host :", MQTT_HOST)
            print("Port :", MQTT_PORT)

            # Dengarkan perintah kontrol dari dashboard
            result, _mid = self.client.subscribe(MQTT_TOPIC_CONTROL, qos=1)
            print("[MQTT] Subscribe kontrol:", MQTT_TOPIC_CONTROL, "rc=", result)

            # Kirim status awal dalam kondisi aman
            self._send_heartbeat()

        else:

            self.connected = False

            print(
                "[MQTT] Connection failed, rc =",
                rc
            )


    # =====================================================
    # CALLBACK CONTROL COMMAND
    # =====================================================

    def on_message(self, client, userdata, message):
        if message.topic != MQTT_TOPIC_CONTROL:
            return
        try:
            command = message.payload.decode("utf-8").strip().upper()
        except Exception:
            return
        if command not in ("START", "STOP"):
            print("[MQTT] Perintah kontrol tidak dikenal:", command)
            return
        with self._control_lock:
            self._pending_control = command
        print("[MQTT] Perintah diterima:", command)

    def consume_control_command(self):
        """Ambil satu perintah kontrol untuk diproses main thread."""
        with self._control_lock:
            command = self._pending_control
            self._pending_control = None
        return command

    # =====================================================
    # CALLBACK DISCONNECT
    # =====================================================

    def on_disconnect(self, client, userdata, rc):

        self.connected = False

        print(
            "[MQTT] Connection disconnected, rc =",
            rc
        )


    # =====================================================
    # CONNECT
    # =====================================================

    def connect(self, timeout=5):

        print()
        print("[MQTT] Connecting to Mosquitto...")
        print(
            "[MQTT] Broker:",
            MQTT_HOST,
            ":",
            MQTT_PORT
        )

        try:

            # =================================================
            # ASYNC CONNECT
            # =================================================

            self.client.connect_async(
                MQTT_HOST,
                MQTT_PORT,
                keepalive=60
            )

            # =================================================
            # START NETWORK LOOP
            # =================================================

            self.client.loop_start()

            # =================================================
            # START HEARTBEAT
            # =================================================

            self._start_heartbeat()

            # =================================================
            # WAIT CONNECTION
            # =================================================

            start_time = time.time()

            while not self.connected:

                if time.time() - start_time >= timeout:

                    print(
                        "[MQTT] Belum tersambung dalam",
                        timeout,
                        "detik."
                    )

                    print(
                        "[MQTT] Paho akan tetap mencoba reconnect."
                    )

                    return False

                time.sleep(0.1)

            print("[MQTT] Connection berhasil.")

            return True

        except Exception as e:

            print("[MQTT] ERROR CONNECT:", e)

            self.connected = False

            return False


    # =====================================================
    # HEARTBEAT
    # =====================================================

    def _send_heartbeat(self):

        if not self.connected:
            return False

        if self.mission_running:

            state = "running"

        else:

            state = "idle"

        payload = {

            "state": state,

            # Dashboard membaca centimeter
            "distance_cm": self.distance_m * 100.0,

            "detections": self.detection_count
        }

        try:

            result = self.client.publish(

                MQTT_TOPIC_STATUS,

                json.dumps(
                    _json_safe(payload),
                    allow_nan=False
                ),

                # Heartbeat tidak perlu menahan robot
                qos=0,

                # Dashboard selalu mendapat status terakhir
                retain=True
            )

            return (
                result.rc
                == mqtt.MQTT_ERR_SUCCESS
            )

        except Exception as e:

            print(
                "[MQTT] Heartbeat error:",
                e
            )

            return False


    # =====================================================
    # HEARTBEAT LOOP
    # =====================================================

    def _heartbeat_loop(self):

        while not self._stop_heartbeat.wait(
            HEARTBEAT_SEC
        ):

            self._send_heartbeat()


    # =====================================================
    # START HEARTBEAT
    # =====================================================

    def _start_heartbeat(self):

        if (
            self._heartbeat_thread
            and self._heartbeat_thread.is_alive()
        ):

            return

        self._stop_heartbeat.clear()

        self._heartbeat_thread = threading.Thread(

            target=self._heartbeat_loop,

            daemon=True,

            name="AXIS-MQTT-Heartbeat"
        )

        self._heartbeat_thread.start()


    # =====================================================
    # START MISSION
    # =====================================================

    def start_mission(self):

        """
        Dipanggil ketika AXIS benar-benar mulai menjalankan misi.

        Mengirim:

        plant/mission

        {
            "event": "start"
        }
        """

        # =================================================
        # RESET STATUS MISSION
        # =================================================

        self.mission_running = True

        self.distance_m = 0.0

        self.detection_count = 0

        print()
        print("========================================")
        print("[MQTT] AXIS MISSION START")
        print("========================================")

        # =================================================
        # CEK KONEKSI
        # =================================================

        if not self.connected:

            print(
                "[MQTT] Tidak terhubung."
            )

            print(
                "[MQTT] Mission start belum dikirim."
            )

            return False

        # =================================================
        # PAYLOAD
        # =================================================

        payload = {
            "event": "start"
        }

        try:

            message = json.dumps(
                payload,
                allow_nan=False
            )

            # Hapus hasil misi lama (retained) supaya dashboard tidak
            # menampilkan data misi sebelumnya saat misi baru berjalan
            self.client.publish(
                MQTT_TOPIC_MISSION,
                b"",
                qos=1,
                retain=True
            )

            result = self.client.publish(

                MQTT_TOPIC_MISSION,

                message,

                # Mission start penting
                qos=1,

                # Jangan retain
                retain=False
            )

            # Tunggu sampai Paho menyelesaikan publish
            result.wait_for_publish(
                timeout=5
            )

            if result.is_published():

                print(
                    "[MQTT] Mission start sent"
                )

            else:

                print(
                    "[MQTT] Mission start FAILED"
                )

                return False

            # =================================================
            # STATUS RUNNING
            # =================================================

            self._send_heartbeat()

            return True

        except Exception as e:

            print(
                "[MQTT] Mission start error:",
                e
            )

            return False


    # =====================================================
    # UPDATE STATUS
    # =====================================================

    def update_status(
        self,
        distance_m=None,
        detections=None
    ):

        """
        Hanya meng-update data internal.

        Tidak publish langsung.

        Heartbeat thread akan mengirim
        data tersebut setiap 2 detik.
        """

        try:

            if distance_m is not None:

                value = _to_float(
                    distance_m,
                    0.0
                )

                self.distance_m = value


            if detections is not None:

                self.detection_count = _to_int(
                    detections,
                    0
                )

            return True

        except Exception as e:

            print(
                "[MQTT] update_status error:",
                e
            )

            return False


    # =====================================================
    # CLEAN DETECTIONS
    # =====================================================

    def _clean_detections(
        self,
        detections
    ):

        cleaned = []

        for detection in detections or []:

            disease = str(
                detection.get(
                    "disease",
                    ""
                )
            )

            # =============================================
            # DETECTION
            # =============================================

            cleaned.append({

                "id": _to_int(
                    detection.get("id"),
                    len(cleaned) + 1
                ),

                "disease": disease,

                "confidence": _to_float(
                    detection.get("confidence"),
                    0.0
                ),

                "frame": _to_int(
                    detection.get("frame"),
                    0
                ),

                "timestamp_s": _to_float(
                    detection.get("timestamp_s"),
                    0.0
                ),

                "distance_m": _to_float(
                    detection.get("distance_m"),
                    0.0
                )
            })

        return cleaned


    # =====================================================
    # PUBLISH MISSION RESULT
    # =====================================================

    def publish_mission_result(
        self,
        mission_data,
        wait=5
    ):

        """
        Mengirim hasil akhir mission ke:

            plant/mission

        dengan:

            "event": "mission_result"
            "robot": "AXIS"
        """

        print()
        print("========================================")
        print("[MQTT] PREPARING MISSION RESULT")
        print("========================================")

        # =================================================
        # TUNGGU RECONNECT
        # =================================================

        start_wait = time.time()

        while not self.connected:

            if time.time() - start_wait >= wait:

                print(
                    "[MQTT] Tidak terhubung."
                )

                print(
                    "[MQTT] Hasil mission TIDAK dikirim."
                )

                return False

            time.sleep(0.1)

        try:

            # =================================================
            # COPY DATA
            # =================================================

            payload = dict(
                mission_data
            )

            # =================================================
            # EVENT
            # =================================================

            payload["event"] = "mission_result"

            payload["robot"] = "AXIS"

            # =================================================
            # DATA PERJALANAN
            # =================================================

            float_keys = (

                "distance_actual_m",

                "distance_travelled_m",

                "total_time_s",

                "average_speed_mps",

                "encoder_average_pulse"
            )

            for key in float_keys:

                if key in payload:

                    payload[key] = _to_float(
                        payload[key]
                    )

            # =================================================
            # ENCODER
            # =================================================

            for key in (

                "encoder_1_pulse",

                "encoder_2_pulse"

            ):

                if key in payload:

                    payload[key] = _to_int(
                        payload[key]
                    )

            # =================================================
            # DETECTIONS
            # =================================================

            payload["detections"] = (
                self._clean_detections(
                    payload.get("detections")
                )
            )

            print(
                "[MQTT] Jumlah detection:",
                len(payload["detections"])
            )

        except Exception:

            print(
                "[MQTT] Gagal menyusun hasil mission:"
            )

            traceback.print_exc()

            return False

        # =================================================
        # PUBLISH
        # =================================================

        # retain=True: dashboard yang dibuka / reconnect SETELAH finish
        # tetap menerima hasil misi terakhir
        ok = self._publish(
            MQTT_TOPIC_MISSION,
            payload,
            wait=wait,
            retain=True
        )

        # =================================================
        # MISSION SELESAI
        # =================================================

        if ok:

            self.mission_running = False

            self.detection_count = 0

            # Dashboard kembali idle
            self._send_heartbeat()

            print(
                "[MQTT] Hasil misi berhasil dikirim."
            )

        else:

            print(
                "[MQTT] Hasil misi GAGAL dikirim."
            )

        return ok


    # =====================================================
    # INTERNAL PUBLISH
    # =====================================================

    def _publish(
        self,
        topic,
        payload,
        wait=5,
        retain=False
    ):

        if not self.connected:

            print(
                "[MQTT] Tidak terhubung."
            )

            return False

        try:

            # =================================================
            # JSON
            # =================================================

            message = json.dumps(

                _json_safe(payload),

                allow_nan=False,

                default=_json_default
            )

            # =================================================
            # PUBLISH QoS 1
            # =================================================

            result = self.client.publish(

                topic,

                message,

                qos=1,

                retain=retain
            )

            if result.rc != mqtt.MQTT_ERR_SUCCESS:

                print(
                    "[MQTT] Publish request gagal:",
                    result.rc
                )

                return False

            # =================================================
            # TUNGGU PUBLIKASI
            # =================================================

            result.wait_for_publish(
                timeout=wait
            )

            # =================================================
            # CEK
            # =================================================

            if result.is_published():

                print()
                print("[MQTT] PUBLISH OK")
                print("Topic  :", topic)
                print("Payload:", message)

                return True

            print(
                "[MQTT] PUBLISH TIMEOUT"
            )

            return False

        except Exception as e:

            print(
                "[MQTT] Publish error:",
                e
            )

            return False


    # =====================================================
    # DISCONNECT
    # =====================================================

    def disconnect(self):

        print()
        print("[MQTT] Disconnecting...")

        try:

            # =================================================
            # STOP HEARTBEAT
            # =================================================

            self._stop_heartbeat.set()

            # =================================================
            # KIRIM OFFLINE NORMAL
            # =================================================

            if self.connected:

                payload = {
                    "state": "offline"
                }

                result = self.client.publish(

                    MQTT_TOPIC_STATUS,

                    json.dumps(payload),

                    qos=1,

                    retain=True
                )

                result.wait_for_publish(
                    timeout=2
                )

                print(
                    "[MQTT] Offline status sent"
                )

            # =================================================
            # STOP NETWORK LOOP
            # =================================================

            self.client.loop_stop()

            # =================================================
            # DISCONNECT
            # =================================================

            self.client.disconnect()

        except Exception as e:

            print(
                "[MQTT] Disconnect error:",
                e
            )

        finally:

            self.connected = False

        print(
            "[MQTT] Disconnected"
        )


# =========================================================
# TEST MQTT CLIENT
# =========================================================

if __name__ == "__main__":

    axis = AXISMQTT()

    # =====================================================
    # CONNECT
    # =====================================================

    axis.connect()

    # =====================================================
    # START MISSION
    # =====================================================

    axis.start_mission()

    # =====================================================
    # SIMULASI STATUS
    # =====================================================

    for jarak in (
        2.0,
        5.24,
        8.67,
        12.0,
        17.12
    ):

        axis.update_status(
            distance_m=jarak,
            detections=3
        )

        time.sleep(2)

    # =====================================================
    # SIMULASI HASIL
    # =====================================================

    mission_data = {

        "distance_actual_m": 17.12,

        "distance_travelled_m": 17.35,

        "total_time_s": 34.24,

        "average_speed_mps": 0.5064,

        "encoder_1_pulse": 1690,

        "encoder_2_pulse": 1700,

        "encoder_average_pulse": 1695.0,

        "detections": [

            {
                "id": 1,
                "disease": "Early Blight",
                "confidence": 0.87,
                "frame": 150,
                "timestamp_s": 10.35,
                "distance_m": 5.24
            },

            {
                "id": 2,
                "disease": "Yellow Leaf Curl Virus",
                "confidence": 0.91,
                "frame": 225,
                "timestamp_s": 15.82,
                "distance_m": 8.67
            }
        ]
    }

    # =====================================================
    # FINISH
    # =====================================================

    print()
    print("Simulasi AXIS FINISH...")

    axis.publish_mission_result(
        mission_data
    )

    # Beri waktu heartbeat/status idle
    time.sleep(1)

    # =====================================================
    # DISCONNECT
    # =====================================================

    axis.disconnect()

