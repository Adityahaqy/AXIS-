# =========================================================
# AXIS CONFIGURATION
# =========================================================


# =========================================================
# YOLO11n NCNN
# =========================================================

PARAM = "/home/pi/yolov5/NCNN2/model.ncnn.param"
BIN = "/home/pi/yolov5/NCNN2/model.ncnn.bin"

IMG = 320
CONF = 0.25
IOU = 0.45


# =========================================================
# CLASS YOLO (3 KELAS)
# =========================================================

# Model terbaru dilatih menggunakan 3 kelas.
MODEL_NUM_CLASSES = 3

# Indeks output model -> nama kelas.
CLASS_MAP = {
    0: "Early Blight",
    1: "Tomato Healthy",
    2: "Yellow Leaf Curl Virus"
}

CLASSES = list(CLASS_MAP.values())


# =========================================================
# CLASS YANG DIABAIKAN
# =========================================================

# Tidak ada kelas tomat yang diabaikan; ketiga kelas ditampilkan dan dikirim.

IGNORED_CLASSES = set()


# =========================================================
# WEBCAM
# =========================================================

CAMERA_ID = 0
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480


# =========================================================
# VIDEO HASIL MISI
# =========================================================

# Video deteksi disimpan setelah misi FINISH dan hasil misi dikirim ke MQTT.
VIDEO_SAVE_DIR = "/home/pi/axis_videos"

# FPS cadangan jika kamera tidak melaporkan FPS yang valid.
VIDEO_FALLBACK_FPS = 20.0


# =========================================================
# FRAME SKIPPING
# =========================================================

DETECT_EVERY_N_FRAMES = 3


# =========================================================
# DETECTION CONFIRMATION
# =========================================================

DETECTION_CONFIRM_FRAMES = 2


# =========================================================
# JARAK AKTUAL LINTASAN
# Satuan: meter
# =========================================================

JARAK_AKTUAL = 17.12

# =========================================================
# KALIBRASI JARAK U-TURN
# Satuan: meter
# =========================================================

# Tambahan jarak yang terlewat karena encoder distance
# dimatikan selama U-turn. Isi berdasarkan hasil pengukuran
# aktual lintasan U-turn. Nilai awal 0.0 agar tidak
# menambahkan jarak yang belum dikalibrasi.
UTURN_EXTRA_DISTANCE_M = 0.0



# =========================================================
# MQTT WEBSOCKET
# =========================================================

MQTT_HOST = "raspberrypi.local"
MQTT_PORT = 9001
MQTT_CLIENT_ID = "AXIS"

MQTT_TOPIC_MISSION = "plant/mission"


# =========================================================
# LINE SENSOR
# =========================================================

# GPIO BCM
L = 17
R = 5


# =========================================================
# MOTOR DRIVER - L298N
# =========================================================

# Motor kiri
IN1 = 22
IN2 = 23

# Motor kanan
IN3 = 25
IN4 = 24

# PWM
ENA = 12
ENB = 13


# =========================================================
# PWM
# =========================================================

PWM_FREQ = 38

# Kecepatan normal mengikuti garis
FL = 12
FR = 13.7

# Kecepatan koreksi line follower
FAST = 14.5
SLOW = 0


# =========================================================
# U-TURN
# =========================================================

TURN_SPEED = 15

# Batas waktu maksimum U-turn
TURN_TIMEOUT = 4.0

# Target pulsa U-turn
#
# PENTING:
# TARGET_PULSE_TURN berbeda dengan pulsa perjalanan.
# Nilai ini hanya digunakan untuk menentukan kapan
# U-turn berhenti.
#
# PPR = 20
# Target saat ini = 19 pulsa rata-rata
TARGET_PULSE_TURN = 19


# =========================================================
# SEARCH LINE
# =========================================================

SEARCH_SPEED = 5
SEARCH_TIMEOUT = 5.0


# =========================================================
# KICK U-TURN
# =========================================================

# Dorongan awal motor sebelum U-turn normal
KICK_DUTY = 35
KICK_TIME = 0.08


# =========================================================
# LINE SENSOR CONFIRMATION
# =========================================================

# Berapa kali pembacaan harus konsisten ketika
# meninggalkan START
LEAVE_CONFIRM = 6

# Berapa kali pembacaan 1,1 harus konsisten
# untuk dianggap sebagai marker CHECKPOINT/FINISH
CHECKPOINT_CONFIRM = 20


# =========================================================
# START EXIT PROTECTION
# =========================================================

# Robot harus sudah menempuh minimal sejumlah pulsa
# sebelum marker 1,1 boleh dianggap CHECKPOINT.
#
# Tujuan:
# Mencegah garis START langsung terbaca sebagai
# CHECKPOINT setelah robot mulai bergerak.
#
# Nilai ini menggunakan rata-rata encoder 1 dan 2.
MIN_PULSE_AFTER_START = 30


# =========================================================
# ENCODER
# =========================================================

# Encoder 1 = roda KIRI
# Encoder 2 = roda KANAN
#
# GPIO BCM
RPM_SENSOR_1 = 26
RPM_SENSOR_2 = 16


# =========================================================
# ENCODER PULSE
# =========================================================

# Jumlah slot/pulse dalam satu putaran roda
#
# Jangan diubah menjadi 40.
# Pengujian sebelumnya membuktikan PPR = 20
# sudah menghasilkan jarak yang sesuai.
ENCODER_CALIBRATION = 2.475
ENCODER_BOUNCETIME_MS = 1
RPM_INTERVAL = 1.0
PPR = 20


# =========================================================
# RODA
# =========================================================

# Diameter roda dalam meter
DIAMETER = 0.0643


# =========================================================
# PERHITUNGAN RODA
# =========================================================

# Keliling roda:
# circumference = pi × diameter
#
# Tidak perlu ditulis manual karena dihitung
# langsung oleh encoder.py menggunakan math.pi.


# =========================================================
# ENCODER EVENT DETECTION
# =========================================================

# Encoder menggunakan:
#
# GPIO FALLING EDGE
# PUD_UP
#
# Bouncing/debouncing sangat kecil karena sensor
# encoder menghasilkan pulsa digital.
#
# Nilai ini digunakan oleh gpio.add_event_detect().
ENCODER_BOUNCETIME_MS = 1


# =========================================================
# RPM MONITOR
# =========================================================

# Interval penghitungan RPM
# Satuan: detik
RPM_INTERVAL = 1.0


# =========================================================
# STATUS PENGUKURAN
# =========================================================

# Perjalanan yang dihitung encoder:
#
# START
#   ↓
# CHECKPOINT
#   ↓
# U-TURN
#   ↓
# SEARCH
#   ↓
# CHECKPOINT → FINISH
#
# Encoder distance hanya aktif ketika robot
# sedang menempuh jalur yang ingin dihitung.
#
# U-turn dan search TIDAK masuk perhitungan jarak.


# =========================================================
# EXPECTED CALIBRATION
# =========================================================

# Informasi referensi hasil pengujian sebelumnya.
#
# Bukan parameter yang digunakan dalam program.
# Hanya dokumentasi untuk kalibrasi.

EXPECTED_TOTAL_PULSE = 1690

EXPECTED_DISTANCE_M = 17.12

