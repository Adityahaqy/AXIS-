import RPi.GPIO as gpio
import time
import threading
import math

from config import (
    RPM_SENSOR_1,
    RPM_SENSOR_2,
    PPR,
    DIAMETER,
    RPM_INTERVAL,
    ENCODER_CALIBRATION
)


# =========================================================
# GPIO SETUP
# =========================================================

gpio.setmode(gpio.BCM)
gpio.setwarnings(False)

gpio.setup(
    RPM_SENSOR_1,
    gpio.IN,
    pull_up_down=gpio.PUD_UP
)

gpio.setup(
    RPM_SENSOR_2,
    gpio.IN,
    pull_up_down=gpio.PUD_UP
)


# =========================================================
# KONSTANTA
# =========================================================

KELILING = math.pi * DIAMETER


# =========================================================
# COUNTER
# =========================================================

# Pulse yang sedang dihitung untuk RPM
pulse_count_1 = 0
pulse_count_2 = 0

# Total pulse perjalanan
total_pulse_1 = 0
total_pulse_2 = 0

# Pulse khusus U-turn
turn_pulse_1 = 0
turn_pulse_2 = 0

# Snapshot pulse saat checkpoint
checkpoint_pulse_1 = 0
checkpoint_pulse_2 = 0

# RPM terakhir
rpm_value_1 = 0.0
rpm_value_2 = 0.0

# Status
measuring_rpm = False
turning_active = False
running = False

# Thread
polling_thread = None
rpm_thread = None


# =========================================================
# RAW COUNTER
# =========================================================

# Semua pulse yang berhasil dideteksi
raw_pulse_1 = 0
raw_pulse_2 = 0

# Pulse ketika distance measurement OFF
raw_pulse_when_off_1 = 0
raw_pulse_when_off_2 = 0


# =========================================================
# LOCK
# =========================================================

pulse_lock = threading.Lock()
measurement_lock = threading.Lock()


# =========================================================
# STATUS GPIO SEBELUMNYA
# =========================================================

previous_state_1 = None
previous_state_2 = None


# =========================================================
# BACA STATUS MEASUREMENT
# =========================================================

def get_measurement_status():

    with measurement_lock:
        return measuring_rpm


# =========================================================
# HITUNG PULSE ENCODER 1
# =========================================================

def register_pulse_1():

    global pulse_count_1
    global total_pulse_1
    global turn_pulse_1
    global raw_pulse_1
    global raw_pulse_when_off_1

    with pulse_lock:

        # ---------------------------------------------
        # RAW PULSE
        # ---------------------------------------------

        raw_pulse_1 += 1


        # ---------------------------------------------
        # DISTANCE / RPM
        # ---------------------------------------------

        if measuring_rpm:

            pulse_count_1 += 1
            total_pulse_1 += 1

        else:

            raw_pulse_when_off_1 += 1


        # ---------------------------------------------
        # U-TURN
        # ---------------------------------------------

        if turning_active:

            turn_pulse_1 += 1


# =========================================================
# HITUNG PULSE ENCODER 2
# =========================================================

def register_pulse_2():

    global pulse_count_2
    global total_pulse_2
    global turn_pulse_2
    global raw_pulse_2
    global raw_pulse_when_off_2

    with pulse_lock:

        # ---------------------------------------------
        # RAW PULSE
        # ---------------------------------------------

        raw_pulse_2 += 1


        # ---------------------------------------------
        # DISTANCE / RPM
        # ---------------------------------------------

        if measuring_rpm:

            pulse_count_2 += 1
            total_pulse_2 += 1

        else:

            raw_pulse_when_off_2 += 1


        # ---------------------------------------------
        # U-TURN
        # ---------------------------------------------

        if turning_active:

            turn_pulse_2 += 1


# =========================================================
# ENCODER POLLING THREAD
# =========================================================

def encoder_polling():

    global previous_state_1
    global previous_state_2

    print("[ENCODER] Polling thread aktif")

    # -----------------------------------------------------
    # Ambil kondisi awal GPIO
    # -----------------------------------------------------

    previous_state_1 = gpio.input(
        RPM_SENSOR_1
    )

    previous_state_2 = gpio.input(
        RPM_SENSOR_2
    )


    # -----------------------------------------------------
    # POLLING LOOP
    # -----------------------------------------------------

    while running:

        current_state_1 = gpio.input(
            RPM_SENSOR_1
        )

        current_state_2 = gpio.input(
            RPM_SENSOR_2
        )


        # =================================================
        # ENCODER 1
        # HIGH -> LOW = 1 PULSE
        # =================================================

        if (
            previous_state_1 == gpio.HIGH
            and current_state_1 == gpio.LOW
        ):

            register_pulse_1()


        # =================================================
        # ENCODER 2
        # HIGH -> LOW = 1 PULSE
        # =================================================

        if (
            previous_state_2 == gpio.HIGH
            and current_state_2 == gpio.LOW
        ):

            register_pulse_2()


        # -------------------------------------------------
        # Simpan state sekarang
        # -------------------------------------------------

        previous_state_1 = current_state_1
        previous_state_2 = current_state_2


        # -------------------------------------------------
        # Polling interval
        # -------------------------------------------------

        time.sleep(0.0005)


    print("[ENCODER] Polling thread berhenti")


# =========================================================
# RPM MONITOR THREAD
# =========================================================

def rpm_monitor():

    global pulse_count_1
    global pulse_count_2
    global rpm_value_1
    global rpm_value_2

    print("[ENCODER] RPM monitor thread aktif")


    while running:

        time.sleep(RPM_INTERVAL)


        # -------------------------------------------------
        # Ambil pulse RPM
        # -------------------------------------------------

        with pulse_lock:

            p1 = pulse_count_1
            p2 = pulse_count_2

            pulse_count_1 = 0
            pulse_count_2 = 0


        # -------------------------------------------------
        # Cek measurement
        # -------------------------------------------------

        if get_measurement_status():

            rpm_value_1 = (
                p1 / PPR
            ) * (
                60.0 / RPM_INTERVAL
            )

            rpm_value_2 = (
                p2 / PPR
            ) * (
                60.0 / RPM_INTERVAL
            )


            # -------------------------------------------------
            # DEBUG
            # -------------------------------------------------

            with pulse_lock:

                total1 = total_pulse_1
                total2 = total_pulse_2

                raw1 = raw_pulse_1
                raw2 = raw_pulse_2


            print(
                f"\n[RPM] "
                f"E1={rpm_value_1:.2f} RPM | "
                f"E2={rpm_value_2:.2f} RPM | "
                f"TOTAL E1={total1} | "
                f"TOTAL E2={total2}"
            )

            print(
                f"[RAW] "
                f"E1={raw1} | "
                f"E2={raw2}"
            )


        else:

            rpm_value_1 = 0.0
            rpm_value_2 = 0.0


# =========================================================
# INIT ENCODER
# =========================================================

def init_encoder():

    global running
    global polling_thread
    global rpm_thread

    # -----------------------------------------------------
    # Jika sudah aktif
    # -----------------------------------------------------

    if running:

        print(
            "[ENCODER] Monitoring sudah aktif"
        )

        return True


    # -----------------------------------------------------
    # Tes GPIO
    # -----------------------------------------------------

    try:

        test1 = gpio.input(
            RPM_SENSOR_1
        )

        test2 = gpio.input(
            RPM_SENSOR_2
        )

        print()
        print("========================================")
        print("[ENCODER] INITIALIZING POLLING")
        print("========================================")

        print(
            f"[ENCODER] GPIO {RPM_SENSOR_1} "
            f"initial = {test1}"
        )

        print(
            f"[ENCODER] GPIO {RPM_SENSOR_2} "
            f"initial = {test2}"
        )

    except Exception as e:

        print()
        print(
            "[ENCODER] GPIO READ GAGAL"
        )

        print(
            f"[ENCODER] ERROR: {e}"
        )

        return False


    # -----------------------------------------------------
    # Jalankan thread
    # -----------------------------------------------------

    try:

        running = True


        polling_thread = threading.Thread(
            target=encoder_polling,
            daemon=True,
            name="EncoderPolling"
        )

        rpm_thread = threading.Thread(
            target=rpm_monitor,
            daemon=True,
            name="EncoderRPM"
        )


        polling_thread.start()
        rpm_thread.start()


        print(
            "[ENCODER] Polling monitoring aktif"
        )

        print(
            f"[ENCODER] E1 = GPIO{RPM_SENSOR_1}"
        )

        print(
            f"[ENCODER] E2 = GPIO{RPM_SENSOR_2}"
        )

        print(
            f"[ENCODER] PPR = {PPR}"
        )

        print(
            f"[ENCODER] Diameter = "
            f"{DIAMETER} m"
        )

        print(
            f"[ENCODER] Keliling = "
            f"{KELILING:.6f} m"
        )

        print(
            f"[ENCODER] Faktor kalibrasi = "
            f"{ENCODER_CALIBRATION:.3f}"
        )

        print(
            "[ENCODER] Mode = POLLING"
        )

        return True


    except Exception as e:

        running = False

        print()
        print(
            "[ENCODER] THREAD GAGAL"
        )

        print(
            f"[ENCODER] ERROR: {e}"
        )

        return False


# =========================================================
# START DISTANCE MEASUREMENT
# =========================================================

def start_distance_measurement():

    global measuring_rpm
    global pulse_count_1
    global pulse_count_2

    # -----------------------------------------------------
    # Reset window RPM
    # -----------------------------------------------------

    with pulse_lock:

        pulse_count_1 = 0
        pulse_count_2 = 0

        current_total_1 = total_pulse_1
        current_total_2 = total_pulse_2


    # -----------------------------------------------------
    # Distance ON
    # -----------------------------------------------------

    with measurement_lock:

        measuring_rpm = True


    print()
    print(
        "[ENCODER] DISTANCE MEASUREMENT ON"
    )

    print(
        f"[ENCODER] "
        f"Total sebelum ON: "
        f"E1={current_total_1} | "
        f"E2={current_total_2}"
    )


# =========================================================
# STOP DISTANCE MEASUREMENT
# =========================================================

def stop_distance_measurement():

    global measuring_rpm
    global pulse_count_1
    global pulse_count_2

    # -----------------------------------------------------
    # Distance OFF
    # -----------------------------------------------------

    with measurement_lock:

        measuring_rpm = False


    # -----------------------------------------------------
    # Reset RPM window
    # -----------------------------------------------------

    with pulse_lock:

        pulse_count_1 = 0
        pulse_count_2 = 0

        total1 = total_pulse_1
        total2 = total_pulse_2

        raw1 = raw_pulse_1
        raw2 = raw_pulse_2

        off1 = raw_pulse_when_off_1
        off2 = raw_pulse_when_off_2


    print()
    print(
        "[ENCODER] DISTANCE MEASUREMENT OFF"
    )

    print(
        f"[ENCODER] "
        f"TOTAL: E1={total1} | "
        f"E2={total2}"
    )

    print(
        f"[ENCODER] "
        f"RAW: E1={raw1} | "
        f"E2={raw2}"
    )

    print(
        f"[ENCODER] "
        f"OFF: E1={off1} | "
        f"E2={off2}"
    )


# =========================================================
# START TURNING
# =========================================================

def start_turning():

    global turning_active
    global turn_pulse_1
    global turn_pulse_2

    # -----------------------------------------------------
    # Distance harus OFF
    # -----------------------------------------------------

    stop_distance_measurement()


    # -----------------------------------------------------
    # Reset pulse U-turn
    # -----------------------------------------------------

    with pulse_lock:

        turn_pulse_1 = 0
        turn_pulse_2 = 0


    # -----------------------------------------------------
    # Aktifkan U-turn counting
    # -----------------------------------------------------

    turning_active = True


    print()
    print(
        "[ENCODER] U-TURN COUNTING ON"
    )


# =========================================================
# STOP TURNING
# =========================================================

def stop_turning():

    global turning_active

    # -----------------------------------------------------
    # Matikan status turning
    # -----------------------------------------------------

    turning_active = False


    # -----------------------------------------------------
    # Ambil pulse
    # -----------------------------------------------------

    with pulse_lock:

        p1 = turn_pulse_1
        p2 = turn_pulse_2

        avg = (
            p1 + p2
        ) / 2.0

        total1 = total_pulse_1
        total2 = total_pulse_2


    print()
    print(
        "[ENCODER] U-TURN COUNTING OFF"
    )

    print(
        f"[TURNING] "
        f"E1={p1} | "
        f"E2={p2} | "
        f"AVG={avg:.1f}"
    )

    print(
        f"[JOURNEY TOTAL] "
        f"E1={total1} | "
        f"E2={total2}"
    )


# =========================================================
# GET TURN PULSE
# =========================================================

def get_turn_pulse():

    with pulse_lock:

        p1 = turn_pulse_1
        p2 = turn_pulse_2

    avg = (
        p1 + p2
    ) / 2.0

    return (
        p1,
        p2,
        avg
    )


# =========================================================
# SAVE CHECKPOINT
# =========================================================

def save_checkpoint_pulse():

    global checkpoint_pulse_1
    global checkpoint_pulse_2

    with pulse_lock:

        checkpoint_pulse_1 = total_pulse_1
        checkpoint_pulse_2 = total_pulse_2


    print()
    print(
        "[ENCODER] CHECKPOINT SNAPSHOT"
    )

    print(
        f"[CHECKPOINT] "
        f"E1={checkpoint_pulse_1}"
    )

    print(
        f"[CHECKPOINT] "
        f"E2={checkpoint_pulse_2}"
    )

    print(
        f"[CHECKPOINT] "
        f"AVG="
        f"{(checkpoint_pulse_1 + checkpoint_pulse_2) / 2:.1f}"
    )


# =========================================================
# GET SEGMENT PULSE
# =========================================================

def get_segment_pulse():

    with pulse_lock:

        total_1 = total_pulse_1
        total_2 = total_pulse_2

        cp1 = checkpoint_pulse_1
        cp2 = checkpoint_pulse_2


    return {

        "start_checkpoint_encoder1":
            cp1,

        "start_checkpoint_encoder2":
            cp2,

        "start_checkpoint_average":
            (cp1 + cp2) / 2.0,


        "checkpoint_finish_encoder1":
            total_1 - cp1,

        "checkpoint_finish_encoder2":
            total_2 - cp2,

        "checkpoint_finish_average":
            (
                (total_1 - cp1)
                +
                (total_2 - cp2)
            ) / 2.0,


        "total_encoder1":
            total_1,

        "total_encoder2":
            total_2,

        "total_average":
            (total_1 + total_2) / 2.0
    }


# =========================================================
# GET DISTANCE
# =========================================================

def get_distance():

    with pulse_lock:

        # ---------------------------------------------
        # PULSE ASLI
        # ---------------------------------------------

        p1 = total_pulse_1
        p2 = total_pulse_2

        # ---------------------------------------------
        # RPM ASLI
        # ---------------------------------------------

        rpm1 = rpm_value_1
        rpm2 = rpm_value_2


    # =====================================================
    # KALIBRASI PULSE
    # =====================================================

    calibrated_p1 = (
        p1 * ENCODER_CALIBRATION
    )

    calibrated_p2 = (
        p2 * ENCODER_CALIBRATION
    )

    calibrated_average_pulse = (
        calibrated_p1
        +
        calibrated_p2
    ) / 2.0


    # =====================================================
    # PUTARAN SETELAH KALIBRASI
    # =====================================================

    putaran_1 = (
        calibrated_p1 / PPR
    )

    putaran_2 = (
        calibrated_p2 / PPR
    )


    # =====================================================
    # JARAK
    # =====================================================

    distance_1 = (
        putaran_1
        *
        KELILING
    )

    distance_2 = (
        putaran_2
        *
        KELILING
    )


    distance_average = (
        distance_1
        +
        distance_2
    ) / 2.0


    # =====================================================
    # RETURN
    # =====================================================

    return {

        # ---------------------------------------------
        # PULSE ASLI
        # ---------------------------------------------

        "encoder1_pulse":
            p1,

        "encoder2_pulse":
            p2,

        "encoder_average_pulse":
            (p1 + p2) / 2.0,


        # ---------------------------------------------
        # PULSE TERKALIBRASI
        # ---------------------------------------------

        "encoder1_calibrated_pulse":
            calibrated_p1,

        "encoder2_calibrated_pulse":
            calibrated_p2,

        "encoder_average_calibrated_pulse":
            calibrated_average_pulse,


        # ---------------------------------------------
        # PUTARAN
        # ---------------------------------------------

        "rotation_encoder1":
            putaran_1,

        "rotation_encoder2":
            putaran_2,


        # ---------------------------------------------
        # JARAK
        # ---------------------------------------------

        "distance_encoder1_m":
            distance_1,

        "distance_encoder2_m":
            distance_2,

        "distance_m":
            distance_average,


        # ---------------------------------------------
        # RPM
        # ---------------------------------------------

        "rpm_encoder1":
            rpm1,

        "rpm_encoder2":
            rpm2,

        "rpm_average":
            (
                rpm1
                +
                rpm2
            ) / 2.0
    }


# =========================================================
# RESET ENCODER
# =========================================================

def reset_encoder():

    global pulse_count_1
    global pulse_count_2

    global total_pulse_1
    global total_pulse_2

    global turn_pulse_1
    global turn_pulse_2

    global checkpoint_pulse_1
    global checkpoint_pulse_2

    global rpm_value_1
    global rpm_value_2

    global raw_pulse_1
    global raw_pulse_2

    global raw_pulse_when_off_1
    global raw_pulse_when_off_2


    with pulse_lock:

        pulse_count_1 = 0
        pulse_count_2 = 0

        total_pulse_1 = 0
        total_pulse_2 = 0

        turn_pulse_1 = 0
        turn_pulse_2 = 0

        checkpoint_pulse_1 = 0
        checkpoint_pulse_2 = 0

        rpm_value_1 = 0.0
        rpm_value_2 = 0.0

        raw_pulse_1 = 0
        raw_pulse_2 = 0

        raw_pulse_when_off_1 = 0
        raw_pulse_when_off_2 = 0


    print()
    print("========================================")
    print("[ENCODER] SEMUA COUNTER RESET")
    print("========================================")


# =========================================================
# GET PULSE
# =========================================================

def get_pulse():

    with pulse_lock:

        return {

            "pulse_count_1":
                pulse_count_1,

            "pulse_count_2":
                pulse_count_2,


            "total_pulse_1":
                total_pulse_1,

            "total_pulse_2":
                total_pulse_2,


            "turn_pulse_1":
                turn_pulse_1,

            "turn_pulse_2":
                turn_pulse_2,


            "checkpoint_pulse_1":
                checkpoint_pulse_1,

            "checkpoint_pulse_2":
                checkpoint_pulse_2,


            "raw_pulse_1":
                raw_pulse_1,

            "raw_pulse_2":
                raw_pulse_2,


            "raw_pulse_when_off_1":
                raw_pulse_when_off_1,

            "raw_pulse_when_off_2":
                raw_pulse_when_off_2
        }


# =========================================================
# CLEANUP
# =========================================================

def cleanup():

    global running
    global measuring_rpm
    global turning_active

    # -----------------------------------------------------
    # Matikan semua status
    # -----------------------------------------------------

    measuring_rpm = False
    turning_active = False
    running = False


    print()
    print("[ENCODER] Cleanup dimulai")


    # -----------------------------------------------------
    # Tunggu thread berhenti
    # -----------------------------------------------------

    current_thread = threading.current_thread()


    if (
        polling_thread is not None
        and polling_thread is not current_thread
        and polling_thread.is_alive()
    ):

        polling_thread.join(
            timeout=1.0
        )


    if (
        rpm_thread is not None
        and rpm_thread is not current_thread
        and rpm_thread.is_alive()
    ):

        rpm_thread.join(
            timeout=1.0
        )


    print(
        "[ENCODER] Cleanup selesai"
    )
