import RPi.GPIO as gpio
import time

from config import *

from encoder import (
    start_distance_measurement,
    stop_distance_measurement,
    start_turning,
    stop_turning,
    get_turn_pulse,
    get_distance,
    get_measurement_status,
    save_checkpoint_pulse,
    get_segment_pulse
)


gpio.setmode(gpio.BCM)
gpio.setwarnings(False)


# =========================================================
# GPIO SETUP
# =========================================================

gpio.setup(L, gpio.IN)
gpio.setup(R, gpio.IN)

gpio.setup(IN1, gpio.OUT)
gpio.setup(IN2, gpio.OUT)

gpio.setup(IN3, gpio.OUT)
gpio.setup(IN4, gpio.OUT)

gpio.setup(ENA, gpio.OUT)
gpio.setup(ENB, gpio.OUT)


# =========================================================
# AXIS LINE FOLLOWER
# =========================================================

class AXISLineFollower:

    START = 0
    LEAVE_START = 1
    CHECKPOINT = 2
    TURNING = 3
    SEARCH = 4
    RETURN = 5
    FINISH = 6


    # =====================================================
    # INIT
    # =====================================================

    def __init__(self):

        # -------------------------------------------------
        # STATE
        # -------------------------------------------------

        self.state = self.START

        self.left_start = False
        self.left_checkpoint = False

        self.leave_counter = 0
        self.checkpoint_counter = 0
        self.finish_counter = 0

        self.start_time = 0
        self.finish_time = 0

        self._is_moving = False

        # Akumulasi koreksi jarak khusus U-turn.
        # Tidak mengubah perhitungan atau counter encoder.
        self.distance_correction_m = 0.0


        # -------------------------------------------------
        # PWM MOTOR
        # -------------------------------------------------

        self.pl = gpio.PWM(
            ENA,
            PWM_FREQ
        )

        self.pr = gpio.PWM(
            ENB,
            PWM_FREQ
        )

        self.pl.start(0)
        self.pr.start(0)


        # -------------------------------------------------
        # MOTOR OFF
        # -------------------------------------------------

        gpio.output(
            [IN1, IN2, IN3, IN4],
            0
        )


    # =====================================================
    # STOP MOTOR
    # =====================================================

    def stop(self):

        gpio.output(IN1, 0)
        gpio.output(IN2, 0)

        gpio.output(IN3, 0)
        gpio.output(IN4, 0)

        self.pl.ChangeDutyCycle(0)
        self.pr.ChangeDutyCycle(0)

        self._is_moving = False


    # =====================================================
    # EMERGENCY STOP
    # =====================================================

    def emergency_stop(self):

        print("[AXIS] EMERGENCY STOP")

        stop_distance_measurement()

        stop_turning()

        self.stop()


    # =====================================================
    # MOTOR MAJU
    # =====================================================

    def move(
        self,
        left_speed,
        right_speed
    ):

        # MOTOR KIRI
        gpio.output(IN1, 1)
        gpio.output(IN2, 0)

        # MOTOR KANAN
        gpio.output(IN3, 1)
        gpio.output(IN4, 0)

        # PWM
        self.pl.ChangeDutyCycle(left_speed)
        self.pr.ChangeDutyCycle(right_speed)

        self._is_moving = True


    # =====================================================
    # LINE FOLLOWING
    # =====================================================

    def follow(self):

        l = gpio.input(L)
        r = gpio.input(R)


        # -------------------------------------------------
        # 0,0
        # Robot berada pada garis
        # -------------------------------------------------

        if l == 0 and r == 0:

            self.move(
                FL,
                FR
            )


        # -------------------------------------------------
        # 0,1
        # Koreksi kiri
        # -------------------------------------------------

        elif l == 0 and r == 1:

            self.move(
                SLOW,
                FAST
            )


        # -------------------------------------------------
        # 1,0
        # Koreksi kanan
        # -------------------------------------------------

        elif l == 1 and r == 0:

            self.move(
                FAST,
                SLOW
            )


        # -------------------------------------------------
        # 1,1
        # Marker
        # -------------------------------------------------

        else:

            self.move(
                SLOW,
                SLOW
            )


    # =====================================================
    # DEBUG DISTANCE
    # =====================================================

    def print_distance_debug(
        self,
        label
    ):

        data = get_distance()

        status = get_measurement_status()

        print()
        print("========================================")
        print(f"[DISTANCE] {label}")
        print("========================================")

        print(
            f"Status counting : "
            f"{'ON' if status else 'OFF'}"
        )

        print()

        print(
            f"Encoder 1       : "
            f"{data['encoder1_pulse']} pulsa"
        )

        print(
            f"Encoder 2       : "
            f"{data['encoder2_pulse']} pulsa"
        )

        print(
            f"Rata-rata       : "
            f"{data['encoder_average_pulse']:.1f} pulsa"
        )

        print()

        print(
            f"Jarak Encoder 1 : "
            f"{data['distance_encoder1_m']:.4f} m"
        )

        print(
            f"Jarak Encoder 2 : "
            f"{data['distance_encoder2_m']:.4f} m"
        )

        print(
            f"Jarak rata-rata  : "
            f"{data['distance_m']:.4f} m"
        )

        print("========================================")


    # =====================================================
    # DEBUG SEGMENT PULSE
    # =====================================================

    def print_segment_debug(self):

        data = get_segment_pulse()

        print()
        print("========================================")
        print("[ENCODER] PULSE PERJALANAN")
        print("========================================")

        print()
        print("[START -> CHECKPOINT]")

        print(
            f"Encoder 1 : "
            f"{data['start_checkpoint_encoder1']} pulsa"
        )

        print(
            f"Encoder 2 : "
            f"{data['start_checkpoint_encoder2']} pulsa"
        )

        print(
            f"Rata-rata : "
            f"{data['start_checkpoint_average']:.1f} pulsa"
        )

        print()
        print("[CHECKPOINT -> FINISH]")

        print(
            f"Encoder 1 : "
            f"{data['checkpoint_finish_encoder1']} pulsa"
        )

        print(
            f"Encoder 2 : "
            f"{data['checkpoint_finish_encoder2']} pulsa"
        )

        print(
            f"Rata-rata : "
            f"{data['checkpoint_finish_average']:.1f} pulsa"
        )

        print()
        print("========================================")


    # =====================================================
    # U-TURN
    # =====================================================

    def u_turn(self):

        print()
        print("========================================")
        print("[TURNING] U-TURN ENCODER")
        print("========================================")

        print(
            f"[TURNING] Target rata-rata pulsa = "
            f"{TARGET_PULSE_TURN}"
        )


        # -------------------------------------------------
        # DISTANCE OFF
        # -------------------------------------------------

        stop_distance_measurement()


        # -------------------------------------------------
        # DEBUG
        # -------------------------------------------------

        self.print_distance_debug(
            "SEBELUM U-TURN"
        )


        # -------------------------------------------------
        # MULAI HITUNG PULSA U-TURN
        # -------------------------------------------------

        start_turning()


        # -------------------------------------------------
        # ARAH U-TURN
        # -------------------------------------------------

        gpio.output(IN1, 1)
        gpio.output(IN2, 0)

        gpio.output(IN3, 0)
        gpio.output(IN4, 1)


        # -------------------------------------------------
        # KICK
        # -------------------------------------------------

        self.pl.ChangeDutyCycle(KICK_DUTY)
        self.pr.ChangeDutyCycle(KICK_DUTY)

        time.sleep(KICK_TIME)


        # -------------------------------------------------
        # TURN SPEED
        # -------------------------------------------------

        self.pl.ChangeDutyCycle(TURN_SPEED)
        self.pr.ChangeDutyCycle(TURN_SPEED)

        self._is_moving = True

        t0 = time.time()


        # -------------------------------------------------
        # LOOP U-TURN
        # -------------------------------------------------

        while True:

            p1, p2, avg = get_turn_pulse()

            print(
                f"[TURNING] "
                f"Kiri={p1} | "
                f"Kanan={p2} | "
                f"Rata-rata={avg:.1f}",
                end="\r"
            )


            # TARGET TERCAPAI
            if avg >= TARGET_PULSE_TURN:

                print()
                print("[TURNING] TARGET TERCAPAI")

                print(
                    f"[TURNING] Kiri      = "
                    f"{p1} pulsa"
                )

                print(
                    f"[TURNING] Kanan     = "
                    f"{p2} pulsa"
                )

                print(
                    f"[TURNING] Rata-rata = "
                    f"{avg:.1f} pulsa"
                )

                break


            # TIMEOUT
            if time.time() - t0 > TURN_TIMEOUT:

                print()
                print("[TURNING] TIMEOUT!")

                print(
                    f"[TURNING] Kiri      = "
                    f"{p1} pulsa"
                )

                print(
                    f"[TURNING] Kanan     = "
                    f"{p2} pulsa"
                )

                print(
                    f"[TURNING] Rata-rata = "
                    f"{avg:.1f} pulsa"
                )

                break


            time.sleep(0.005)


        # -------------------------------------------------
        # STOP HITUNG U-TURN
        # -------------------------------------------------

        stop_turning()


        # -------------------------------------------------
        # DISTANCE TETAP OFF
        # -------------------------------------------------

        stop_distance_measurement()


        # -------------------------------------------------
        # MOTOR STOP
        # -------------------------------------------------

        self.stop()

        time.sleep(0.2)

        print("[TURNING] U-TURN selesai")

        # -------------------------------------------------
        # TAMBAHAN KALIBRASI JARAK U-TURN
        # -------------------------------------------------
        # Encoder distance tetap OFF selama U-turn.
        # Tambahkan nilai koreksi satu kali setelah U-turn.
        self.distance_correction_m += UTURN_EXTRA_DISTANCE_M

        print(
            f"[CALIBRATION] Koreksi U-turn = "
            f"{UTURN_EXTRA_DISTANCE_M:.4f} m"
        )

        print(
            f"[CALIBRATION] Total koreksi jarak = "
            f"{self.distance_correction_m:.4f} m"
        )


    # =====================================================
    # SEARCH LINE
    # =====================================================

    def search_line(self):

        print()
        print("[SEARCH] Mencari garis...")


        # -------------------------------------------------
        # SEARCH TIDAK MASUK DISTANCE
        # -------------------------------------------------

        stop_distance_measurement()


        # -------------------------------------------------
        # ARAH PUTAR
        # -------------------------------------------------

        gpio.output(IN1, 1)
        gpio.output(IN2, 0)

        gpio.output(IN3, 0)
        gpio.output(IN4, 1)


        # -------------------------------------------------
        # KICK
        # -------------------------------------------------

        self.pl.ChangeDutyCycle(KICK_DUTY)
        self.pr.ChangeDutyCycle(KICK_DUTY)

        time.sleep(KICK_TIME)


        # -------------------------------------------------
        # SEARCH SPEED
        # -------------------------------------------------

        self.pl.ChangeDutyCycle(SEARCH_SPEED)
        self.pr.ChangeDutyCycle(SEARCH_SPEED)

        self._is_moving = True

        start = time.time()


        # -------------------------------------------------
        # SEARCH LOOP
        # -------------------------------------------------

        while True:

            l = gpio.input(L)
            r = gpio.input(R)

            print(
                f"[SEARCH] L={l} R={r}",
                end="\r"
            )


            # -------------------------------------------------
            # GARIS DITEMUKAN
            # -------------------------------------------------

            if (l, r) == (0, 0):

                self.stop()

                print()
                print("[SEARCH] Garis ditemukan")

                time.sleep(0.15)

                return True


            # -------------------------------------------------
            # TIMEOUT
            # -------------------------------------------------

            if time.time() - start > SEARCH_TIMEOUT:

                self.stop()

                print()
                print("[SEARCH] TIMEOUT")

                return False


            time.sleep(0.01)


    # =====================================================
    # START
    # =====================================================

    def start(self):

        # -------------------------------------------------
        # RESET STATE
        # -------------------------------------------------

        self.state = self.START

        self.left_start = False
        self.left_checkpoint = False

        self.leave_counter = 0
        self.checkpoint_counter = 0
        self.finish_counter = 0

        self.start_time = 0
        self.finish_time = 0


        # -------------------------------------------------
        # DISTANCE OFF
        # -------------------------------------------------

        stop_distance_measurement()


        # -------------------------------------------------
        # MOTOR OFF
        # -------------------------------------------------

        self.stop()

        self.start_time = time.time()


        print()
        print("========================================")
        print("[AXIS] START")
        print("========================================")


    # =====================================================
    # UPDATE
    # =====================================================

    def update(self):

        l = gpio.input(L)
        r = gpio.input(R)


        # =================================================
        # START
        # =================================================

        if self.state == self.START:

            self.stop()


            if (l, r) == (1, 1):

                print()
                print("[START] Robot mulai")

                self.leave_counter = 0
                self.checkpoint_counter = 0
                self.finish_counter = 0


                # -----------------------------------------
                # DISTANCE ON
                # -----------------------------------------

                start_distance_measurement()

                print(
                    "[DISTANCE] "
                    "Pengukuran perjalanan DIMULAI"
                )


                # -----------------------------------------
                # MOTOR MULAI
                # -----------------------------------------

                self.move(
                    FL,
                    FR
                )

                self.state = self.LEAVE_START


        # =================================================
        # LEAVE START
        # =================================================

        elif self.state == self.LEAVE_START:

            self.move(
                FL,
                FR
            )


            # ---------------------------------------------
            # KONFIRMASI MENINGGALKAN START
            # ---------------------------------------------

            if (l, r) != (1, 1):

                self.leave_counter += 1

            else:

                self.leave_counter = 0


            if self.leave_counter >= LEAVE_CONFIRM:

                print()
                print("[RUN] START dilewati")

                self.left_start = True

                self.leave_counter = 0

                self.state = self.CHECKPOINT


        # =================================================
        # CHECKPOINT
        # =================================================

        elif self.state == self.CHECKPOINT:

            self.follow()


            if self.left_start:

                # -----------------------------------------
                # AMBIL PULSE TERKINI
                # -----------------------------------------

                distance_data = get_distance()

                current_pulse = (
                    distance_data[
                        "encoder_average_pulse"
                    ]
                )


                # -----------------------------------------
                # CEK MARKER 1,1
                # -----------------------------------------

                if (l, r) == (1, 1):

                    # -------------------------------------
                    # PROTEKSI START MARKER
                    # -------------------------------------

                    if current_pulse >= MIN_PULSE_AFTER_START:

                        self.checkpoint_counter += 1

                    else:

                        self.checkpoint_counter = 0

                else:

                    self.checkpoint_counter = 0


                # -----------------------------------------
                # CHECKPOINT CONFIRM
                # -----------------------------------------

                if (
                    self.checkpoint_counter
                    >= CHECKPOINT_CONFIRM
                ):

                    print()
                    print(
                        "[CHECKPOINT] Terdeteksi"
                    )

                    print(
                        f"[CHECKPOINT] "
                        f"Pulse saat marker = "
                        f"{current_pulse:.1f}"
                    )


                    # -------------------------------------
                    # DISTANCE OFF
                    # -------------------------------------

                    stop_distance_measurement()


                    # -------------------------------------
                    # SIMPAN SNAPSHOT
                    # -------------------------------------

                    save_checkpoint_pulse()


                    # -------------------------------------
                    # DEBUG
                    # -------------------------------------

                    self.print_distance_debug(
                        "SAMPAI CHECKPOINT"
                    )

                    self.print_segment_debug()


                    self.checkpoint_counter = 0

                    self.state = self.TURNING


        # =================================================
        # TURNING
        # =================================================

        elif self.state == self.TURNING:

            self.u_turn()

            self.state = self.SEARCH


        # =================================================
        # SEARCH
        # =================================================

        elif self.state == self.SEARCH:

            found = self.search_line()


            if found:

                # -----------------------------------------
                # SEARCH OFF
                # -----------------------------------------

                stop_distance_measurement()


                # -----------------------------------------
                # RETURN COUNTING ON
                # -----------------------------------------

                start_distance_measurement()

                print()
                print(
                    "[DISTANCE] "
                    "Pengukuran RETURN DIMULAI"
                )


                # -----------------------------------------
                # DEBUG
                # -----------------------------------------

                self.print_distance_debug(
                    "SETELAH SEARCH / "
                    "SEBELUM RETURN"
                )


                print(
                    "[RETURN] Kembali ke START"
                )


                self.left_checkpoint = False
                self.finish_counter = 0

                self.state = self.RETURN


            else:

                print(
                    "[ERROR] "
                    "Garis tidak ditemukan"
                )

                self.stop()

                return False


        # =================================================
        # RETURN
        # =================================================

        elif self.state == self.RETURN:

            self.follow()


            # -------------------------------------------------
            # MENINGGALKAN CHECKPOINT
            # -------------------------------------------------

            if not self.left_checkpoint:

                if (l, r) != (1, 1):

                    self.left_checkpoint = True

                    self.finish_counter = 0

                    print(
                        "[RETURN] "
                        "Checkpoint dilewati"
                    )


            # -------------------------------------------------
            # SUDAH MENINGGALKAN CHECKPOINT
            # -------------------------------------------------

            else:

                if (l, r) == (1, 1):

                    self.finish_counter += 1

                else:

                    self.finish_counter = 0


                # ---------------------------------------------
                # FINISH
                # ---------------------------------------------

                if (
                    self.finish_counter
                    >= CHECKPOINT_CONFIRM
                ):

                    self.finish_time = time.time()


                    # -----------------------------------------
                    # DISTANCE OFF
                    # -----------------------------------------

                    stop_distance_measurement()


                    # -----------------------------------------
                    # MOTOR STOP
                    # -----------------------------------------

                    self.stop()


                    print()
                    print(
                        "[FINISH] START terdeteksi"
                    )


                    # -----------------------------------------
                    # DEBUG TOTAL
                    # -----------------------------------------

                    self.print_distance_debug(
                        "FINISH / TOTAL PERJALANAN"
                    )


                    # -----------------------------------------
                    # DEBUG SEGMENT
                    # -----------------------------------------

                    self.print_segment_debug()


                    self.finish_counter = 0

                    self.state = self.FINISH


        # =================================================
        # FINISH
        # =================================================

        elif self.state == self.FINISH:

            self.stop()

            return False


        return True


    # =====================================================
    # RELEASE
    # =====================================================

    def release(self):

        print("[AXIS] Release")


        # -------------------------------------------------
        # DISTANCE OFF
        # -------------------------------------------------

        stop_distance_measurement()


        # -------------------------------------------------
        # TURNING OFF
        # -------------------------------------------------

        stop_turning()


        # -------------------------------------------------
        # MOTOR OFF
        # -------------------------------------------------

        self.stop()


        # -------------------------------------------------
        # PWM OFF
        # -------------------------------------------------

        self.pl.stop()
        self.pr.stop()
