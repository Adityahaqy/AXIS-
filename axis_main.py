import cv2
import time
import os

from config import (
    CAMERA_ID,
    CAMERA_WIDTH,
    CAMERA_HEIGHT,
    DETECT_EVERY_N_FRAMES,
    DETECTION_CONFIRM_FRAMES,
    JARAK_AKTUAL,
    VIDEO_SAVE_DIR,
    VIDEO_FALLBACK_FPS
)

from detector import AXISDetector

from encoder import (
    init_encoder,
    reset_encoder,
    get_distance,
    cleanup as encoder_cleanup
)

from line_follower import AXISLineFollower

from mqtt_client import AXISMQTT, MQTT_TOPIC_CONTROL

# =========================================================
# AXIS MAIN PROGRAM
# =========================================================

def _run_once():

    print("========================================")
    print("        AXIS ROBOT SYSTEM")
    print("Autonomous eXploration and Inspection System")
    print("========================================")

    cap = None
    detector = None
    mqtt = None
    robot = None

    mission_start_time = None
    mission_finish_time = None

    mission_completed = False
    encoder_started = False

    # Menandakan start_mission() sudah pernah dipanggil
    mqtt_mission_started = False

    # Program/MQTT tetap hidup dalam IDLE. Kamera dan vision baru aktif
    # setelah perintah START diterima dari dashboard.
    remote_run_enabled = False


    # =====================================================
    # CAMERA (LAZY OPEN: HANYA SAAT START DASHBOARD)
    # =====================================================
    # Kamera sengaja tidak dibuka saat program boot/IDLE.
    cap = None


    # =====================================================
    # LOAD NCNN MODEL
    # =====================================================

    print("[2] Loading YOLO NCNN model...")

    try:

        detector = AXISDetector()

        print("NCNN model OK")

    except Exception as e:

        print("ERROR NCNN:", e)

        cap.release()

        return


    # =====================================================
    # MQTT
    # =====================================================

    print("[3] Connecting MQTT...")

    try:

        mqtt = AXISMQTT()

        mqtt_connected = mqtt.connect()

        if not mqtt_connected:

            print(
                "WARNING: MQTT belum terhubung."
            )

            print(
                "AXIS tetap menjalankan robot."
            )

            print(
                "Paho akan mencoba reconnect "
                "di background."
            )

        else:

            print("MQTT connected")

    except Exception as e:

        print(
            "WARNING: MQTT error:",
            e
        )

        mqtt = None


    # =====================================================
    # ENCODER
    # =====================================================

    print("[4] Starting encoder...")

    try:

        # -------------------------------------------------
        # RESET COUNTER
        # -------------------------------------------------

        reset_encoder()

        print("Encoder counter reset")

        # -------------------------------------------------
        # INIT ENCODER
        # -------------------------------------------------

        encoder_started = init_encoder()

        if not encoder_started:

            raise RuntimeError(
                "Encoder gagal diinisialisasi"
            )

        print("Encoder started")

    except Exception as e:

        print()
        print("========================================")
        print("ERROR ENCODER")
        print("========================================")
        print(e)
        print()
        print(
            "AXIS tidak akan menjalankan motor."
        )
        print(
            "Periksa GPIO encoder."
        )
        print("========================================")

        # Encoder cleanup
        try:

            encoder_cleanup()

        except Exception:

            pass

        # Camera cleanup
        if cap is not None:

            try:

                cap.release()

            except Exception:

                pass

        # Detector cleanup
        if detector is not None:

            try:

                detector.release()

            except Exception:

                pass

        # MQTT cleanup
        if mqtt is not None:

            try:

                mqtt.disconnect()

            except Exception:

                pass

        return


    # =====================================================
    # LINE FOLLOWER
    # =====================================================

    print("[5] Starting line follower...")

    try:

        robot = AXISLineFollower()

    except Exception as e:

        print(
            "ERROR Line Follower:",
            e
        )

        # Encoder cleanup
        if encoder_started:

            try:

                encoder_cleanup()

            except Exception:

                pass

        # Camera
        if cap is not None:

            try:

                cap.release()

            except Exception:

                pass

        # Detector
        if detector is not None:

            try:

                detector.release()

            except Exception:

                pass

        # MQTT
        if mqtt is not None:

            try:

                mqtt.disconnect()

            except Exception:

                pass

        return


    print("AXIS READY")
    print("----------------------------------------")


    # =====================================================
    # VIDEO REKAMAN MISI
    # =====================================================

    video_writer = None
    video_temp_path = None
    video_final_path = None

    # =====================================================
    # DETECTION VARIABLES
    # =====================================================

    frame_count = 0

    last_detections = []

    last_disease = None

    confirm_count = 0

    elapsed = 0.0

    detection_recorded = False


    # =====================================================
    # HASIL DETEKSI
    # =====================================================

    detection_results = []


    # =====================================================
    # MAIN LOOP
    # =====================================================

    try:

        while True:

            # =================================================
            # REMOTE CONTROL (MQTT)
            # =================================================
            command = mqtt.consume_control_command() if mqtt is not None else None

            if command == "START":
                if not remote_run_enabled:
                    print("[REMOTE] START diterima. Membuka kamera...")
                    cap = cv2.VideoCapture(CAMERA_ID)
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
                    if not cap.isOpened():
                        print("ERROR: Webcam tidak dapat dibuka. Kembali ke IDLE.")
                        cap.release()
                        cap = None
                        robot.stop()
                        continue
                    ret_test, test_frame = cap.read()
                    if not ret_test or test_frame is None or test_frame.size == 0:
                        print("ERROR: Kamera terbuka tetapi frame tidak terbaca. Kembali ke IDLE.")
                        cap.release()
                        cap = None
                        robot.stop()
                        continue
                    robot.start()  # reset state dan motor tetap OFF sampai sensor START
                    remote_run_enabled = True
                    mission_start_time = None
                    mission_finish_time = None
                    mission_completed = False
                    mqtt_mission_started = False
                    frame_count = 0
                    last_detections = []
                    last_disease = None
                    confirm_count = 0
                    elapsed = 0.0
                    detection_recorded = False
                    detection_results.clear()
                    video_writer = None
                    video_temp_path = None
                    video_final_path = None
                    print("[REMOTE] Kamera aktif. Menunggu sensor garis START.")

            elif command == "STOP":
                remote_run_enabled = False
                robot.emergency_stop()
                robot.start()  # kembali ke state START dengan PWM 0
                mission_start_time = None
                mission_finish_time = None
                mission_completed = False
                mqtt_mission_started = False

                # Buang rekaman sementara jika misi dihentikan manual.
                if video_writer is not None:
                    video_writer.release()
                    video_writer = None
                if video_temp_path and os.path.exists(video_temp_path):
                    try:
                        os.remove(video_temp_path)
                    except OSError:
                        pass
                video_temp_path = None
                video_final_path = None

                print("[REMOTE] STOP diterima. Motor dihentikan; kembali ke IDLE.")
                if mqtt is not None:
                    mqtt.mission_running = False
                break

            # Fail-safe: bila MQTT terputus saat robot diizinkan bergerak,
            # hentikan motor. START baru diperlukan setelah koneksi pulih.
            if remote_run_enabled and (mqtt is None or not mqtt.connected):
                remote_run_enabled = False
                robot.emergency_stop()
                robot.start()
                mission_start_time = None
                mission_finish_time = None
                mission_completed = False
                mqtt_mission_started = False

                # Buang rekaman sementara karena misi terhenti oleh fail-safe.
                if video_writer is not None:
                    video_writer.release()
                    video_writer = None
                if video_temp_path and os.path.exists(video_temp_path):
                    try:
                        os.remove(video_temp_path)
                    except OSError:
                        pass
                video_temp_path = None
                video_final_path = None

                print("[SAFETY] MQTT terputus; motor dihentikan. Tekan START lagi setelah tersambung.")
                break

            # =================================================
            # IDLE: TIDAK MEMBUKA/MEMBACA KAMERA, MOTOR OFF
            # =================================================
            if not remote_run_enabled:
                robot.stop()
                time.sleep(0.1)
                continue

            # =================================================
            # READ CAMERA
            # =================================================

            ret, frame = cap.read()

            if (
                not ret
                or frame is None
                or frame.size == 0
            ):

                print(
                    "\nERROR: Webcam frame kosong/gagal!"
                )

                robot.emergency_stop()

                break

            frame_count += 1


            # =================================================
            # YOLO DETECTION
            # =================================================

            if (
                frame_count
                % DETECT_EVERY_N_FRAMES
                == 0
            ):

                start_time_detection = time.time()

                detections = detector.detect(
                    frame
                )

                elapsed = (
                    time.time()
                    - start_time_detection
                )

                last_detections = detections


                # =============================================
                # ADA DETEKSI
                # =============================================

                if len(detections) > 0:

                    best_detection = max(
                        detections,
                        key=lambda x: x["confidence"]
                    )

                    disease = (
                        best_detection["disease"]
                    )

                    confidence = (
                        best_detection["confidence"]
                    )


                    # =============================================
                    # CONFIRM DETECTION
                    # =============================================

                    if disease == last_disease:

                        confirm_count += 1

                    else:

                        last_disease = disease

                        confirm_count = 1

                        detection_recorded = False


                    # =============================================
                    # DETEKSI TERKONFIRMASI
                    # =============================================

                    if (
                        confirm_count
                        >= DETECTION_CONFIRM_FRAMES
                    ):

                        # -----------------------------------------
                        # HANYA SIMPAN SETELAH MISI DIMULAI
                        # -----------------------------------------

                        if (
                            mission_start_time is not None
                            and not detection_recorded
                        ):

                            # Timestamp
                            timestamp_s = (
                                time.time()
                                - mission_start_time
                            )


                            # -------------------------------------
                            # JARAK SAAT DETEKSI
                            # -------------------------------------

                            try:

                                detection_distance_data = (
                                    get_distance()
                                )

                                detection_distance_m = (
                                    float(
                                        detection_distance_data[
                                            "distance_m"
                                        ]
                                    )
                                    + robot.distance_correction_m
                                )

                            except Exception as e:

                                print(
                                    "\n[ENCODER] "
                                    "Gagal mengambil jarak "
                                    "saat deteksi:",
                                    e
                                )

                                detection_distance_m = 0.0


                            # -------------------------------------
                            # DATA DETEKSI
                            # -------------------------------------

                            detection_data = {

                                "id":
                                    len(
                                        detection_results
                                    ) + 1,

                                "disease":
                                    str(
                                        disease
                                    ),

                                "confidence":
                                    float(
                                        confidence
                                    ),

                                "frame":
                                    int(
                                        frame_count
                                    ),

                                "timestamp_s":
                                    float(
                                        timestamp_s
                                    ),

                                "distance_m":
                                    float(
                                        detection_distance_m
                                    )
                            }


                            # -------------------------------------
                            # SIMPAN
                            # -------------------------------------

                            detection_results.append(
                                detection_data
                            )

                            detection_recorded = True


                # =============================================
                # TIDAK ADA DETEKSI
                # =============================================

                else:

                    last_disease = None

                    confirm_count = 0

                    detection_recorded = False


            # =================================================
            # DRAW DETECTION
            # =================================================

            frame = detector.draw(
                frame,
                last_detections,
                elapsed
            )


            # =================================================
            # LINE FOLLOWER
            # =================================================

            previous_state = robot.state

            if remote_run_enabled:
                running = robot.update()
            else:
                # Kamera, deteksi AI, dan dashboard tetap hidup;
                # motor tidak boleh bergerak sebelum START dari web.
                robot.stop()
                running = False

            current_state = robot.state


            # =================================================
            # MQTT - MISSION START
            # =================================================
            #
            # START -> LEAVE_START
            #
            # Ini adalah titik ketika AXIS benar-benar
            # meninggalkan garis START dan mulai misi.
            # =================================================

            if (
                not mqtt_mission_started
                and previous_state == robot.START
                and current_state == robot.LEAVE_START
            ):

                # ---------------------------------------------
                # TIMER MISSION
                # ---------------------------------------------

                mission_start_time = time.time()

                # Mulai merekam video hasil deteksi (frame dengan box/label).
                # File sementara baru dipublikasikan sebagai video final
                # setelah hasil misi selesai dikirim ke MQTT.
                try:
                    os.makedirs(VIDEO_SAVE_DIR, exist_ok=True)

                    stamp = time.strftime("%Y%m%d_%H%M%S")
                    video_final_path = os.path.join(
                        VIDEO_SAVE_DIR,
                        f"AXIS_mission_{stamp}.mp4"
                    )
                    video_temp_path = os.path.join(
                        VIDEO_SAVE_DIR,
                        f"AXIS_mission_{stamp}.pending.mp4"
                    )

                    camera_fps = cap.get(cv2.CAP_PROP_FPS)
                    if not camera_fps or camera_fps < 1 or camera_fps > 120:
                        camera_fps = VIDEO_FALLBACK_FPS

                    height, width = frame.shape[:2]
                    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                    video_writer = cv2.VideoWriter(
                        video_temp_path,
                        fourcc,
                        float(camera_fps),
                        (width, height)
                    )

                    if not video_writer.isOpened():
                        video_writer.release()
                        video_writer = None
                        video_temp_path = None
                        video_final_path = None
                        print("[VIDEO] Gagal membuka VideoWriter.")
                    else:
                        print(
                            f"[VIDEO] Rekaman misi dimulai "
                            f"({width}x{height}, {camera_fps:.1f} FPS)."
                        )

                except Exception as e:
                    video_writer = None
                    video_temp_path = None
                    video_final_path = None
                    print("[VIDEO] Gagal memulai rekaman:", e)

                print()
                print(
                    "[MISSION] Timer dimulai"
                )

                # ---------------------------------------------
                # MQTT START
                # ---------------------------------------------

                if mqtt is not None:

                    try:

                        mqtt_start_ok = (
                            mqtt.start_mission()
                        )

                        if mqtt_start_ok:

                            mqtt_mission_started = True

                            print(
                                "[MQTT] "
                                "Mission start berhasil dikirim."
                            )

                        else:

                            print(
                                "[MQTT] "
                                "Mission start belum terkirim."
                            )

                            print(
                                "[MQTT] "
                                "Client akan tetap mencoba reconnect."
                            )

                    except Exception as e:

                        print(
                            "[MQTT] "
                            "Start mission error:",
                            e
                        )


            # =================================================
            # MQTT - RETRY START MISSION
            # =================================================
            #
            # Jika saat START -> LEAVE_START MQTT belum
            # terkoneksi, kita coba lagi pada loop berikutnya.
            # =================================================

            if (
                mission_start_time is not None
                and not mqtt_mission_started
                and mqtt is not None
            ):

                try:

                    if mqtt.connected:

                        mqtt_start_ok = (
                            mqtt.start_mission()
                        )

                        if mqtt_start_ok:

                            mqtt_mission_started = True

                            print(
                                "[MQTT] "
                                "Mission start berhasil dikirim "
                                "setelah reconnect."
                            )

                except Exception as e:

                    print(
                        "[MQTT] "
                        "Retry start error:",
                        e
                    )


            # =================================================
            # MQTT - UPDATE STATUS
            # =================================================
            #
            # Selama mission sudah dimulai:
            #
            # distance_m = jarak encoder
            # detections = jumlah detection
            #
            # mqtt_client.py akan mengirim heartbeat
            # setiap 2 detik ke:
            #
            # plant/status
            # =================================================

            if (
                mission_start_time is not None
                and mqtt is not None
                and mqtt_mission_started
            ):

                try:

                    current_distance_data = (
                        get_distance()
                    )

                    current_distance_m = (
                        float(
                            current_distance_data[
                                "distance_m"
                            ]
                        )
                        + robot.distance_correction_m
                    )

                    mqtt.update_status(

                        distance_m=
                            current_distance_m,

                        detections=
                            len(
                                detection_results
                            )
                    )

                except Exception as e:

                    print(
                        "[MQTT] "
                        "Update status error:",
                        e
                    )


            # =================================================
            # SIMPAN FRAME VIDEO DETEKSI SELAMA MISI
            # =================================================
            if (
                video_writer is not None
                and frame is not None
                and frame.size > 0
            ):
                try:
                    video_writer.write(frame)
                except Exception as e:
                    print("[VIDEO] Gagal menulis frame:", e)

            # =================================================
            # MISSION FINISH / STOP
            # =================================================

            # Jangan akhiri program ketika masih READY menunggu START.
            # Pemeriksaan FINISH/STOP hanya berlaku setelah kontrol START aktif.
            if remote_run_enabled and not running:

                mission_finish_time = time.time()

                if current_state == robot.FINISH:

                    mission_completed = True

                    print()
                    print(
                        "[AXIS] Mission selesai."
                    )

                else:

                    mission_completed = False

                    print()
                    print(
                        "[AXIS] Robot berhenti "
                        "sebelum FINISH."
                    )

                break


            # =================================================
            # DISPLAY CAMERA
            # =================================================

            if (
                frame is not None
                and frame.size > 0
            ):

                cv2.imshow(
                    "AXIS - Camera",
                    frame
                )


            # =================================================
            # QUIT
            # =================================================

            key = (
                cv2.waitKey(1)
                & 0xFF
            )

            if key == ord("q"):

                print(
                    "Q pressed. "
                    "Stopping AXIS..."
                )

                robot.emergency_stop()

                mission_completed = False

                break


    # =====================================================
    # CTRL + C
    # =====================================================

    except KeyboardInterrupt:

        print()

        print(
            "CTRL+C detected. "
            "Stopping AXIS..."
        )

        mission_completed = False

        if robot is not None:

            robot.emergency_stop()


    # =====================================================
    # ERROR
    # =====================================================

    except Exception as e:

        print()

        print(
            "ERROR:",
            e
        )

        mission_completed = False

        if robot is not None:

            robot.emergency_stop()


    # =====================================================
    # HASIL AKHIR
    # =====================================================

    finally:

        print()
        print("========================================")
        print("          HASIL AKHIR MISI")
        print("========================================")


        # =================================================
        # WAKTU
        # =================================================

        if (
            mission_start_time is not None
            and mission_finish_time is not None
        ):

            total_time = (
                mission_finish_time
                - mission_start_time
            )

        else:

            total_time = 0.0


        # =================================================
        # DATA ENCODER
        # =================================================

        try:

            distance_data = get_distance()

            distance_m = (
                float(
                    distance_data[
                        "distance_m"
                    ]
                )
                + robot.distance_correction_m
            )

            pulse_1 = int(
                distance_data[
                    "encoder1_pulse"
                ]
            )

            pulse_2 = int(
                distance_data[
                    "encoder2_pulse"
                ]
            )

            average_pulse = float(
                distance_data[
                    "encoder_average_pulse"
                ]
            )

        except Exception as e:

            print(
                "[ENCODER] "
                "Gagal mengambil data:",
                e
            )

            distance_m = 0.0

            pulse_1 = 0

            pulse_2 = 0

            average_pulse = 0.0


        # =================================================
        # KECEPATAN
        # =================================================

        if total_time > 0:

            average_speed = (
                distance_m
                / total_time
            )

        else:

            average_speed = 0.0


        # =================================================
        # ERROR JARAK
        # =================================================

        if JARAK_AKTUAL > 0:

            distance_error = (
                abs(
                    distance_m
                    - JARAK_AKTUAL
                )
                / JARAK_AKTUAL
            ) * 100.0

        else:

            distance_error = 0.0


        # =================================================
        # HASIL PERJALANAN
        # =================================================

        print()
        print("[PERJALANAN]")

        print(
            "Jarak aktual        :",
            f"{JARAK_AKTUAL:.2f}",
            "m"
        )

        print(
            "Jarak jelajah robot :",
            f"{distance_m:.4f}",
            "m"
        )

        print(
            "Waktu total jelajah :",
            f"{total_time:.2f}",
            "s"
        )

        print(
            "Kecepatan rata-rata :",
            f"{average_speed:.4f}",
            "m/s"
        )

        print(
            "Error jarak         :",
            f"{distance_error:.2f}",
            "%"
        )


        # =================================================
        # HASIL ENCODER
        # =================================================

        print()
        print("[ENCODER]")

        print(
            "Encoder 1           :",
            pulse_1,
            "pulsa"
        )

        print(
            "Encoder 2           :",
            pulse_2,
            "pulsa"
        )

        print(
            "Rata-rata encoder   :",
            f"{average_pulse:.1f}",
            "pulsa"
        )


        # =================================================
        # HASIL DETEKSI
        # =================================================

        print()
        print("[DAFTAR PENYAKIT]")

        print(
            "Jumlah deteksi      :",
            len(detection_results)
        )

        print(
            "----------------------------------------"
        )


        if len(detection_results) == 0:

            print(
                "Tidak ada penyakit terdeteksi."
            )

        else:

            for result in detection_results:

                print(
                    f"{result['id']}. "
                    f"{result['disease']}"
                )

                print(
                    f"   Confidence : "
                    f"{result['confidence']:.3f}"
                )

                print(
                    f"   Frame      : "
                    f"{result['frame']}"
                )

                print(
                    f"   Timestamp  : "
                    f"{result['timestamp_s']:.2f} s"
                )

                print(
                    f"   Distance   : "
                    f"{result['distance_m']:.4f} m"
                )

                print(
                    "----------------------------------------"
                )


        # =================================================
        # MQTT HASIL MISI
        # =================================================

        if (
            mqtt is not None
            and mission_completed
            and mqtt_mission_started
        ):

            try:

                print()
                print(
                    "[MQTT] "
                    "Mengirim hasil misi..."
                )

                mission_data = {

                    "distance_actual_m":
                        JARAK_AKTUAL,

                    "distance_travelled_m":
                        distance_m,

                    "total_time_s":
                        total_time,

                    "average_speed_mps":
                        average_speed,

                    "encoder_1_pulse":
                        pulse_1,

                    "encoder_2_pulse":
                        pulse_2,

                    "encoder_average_pulse":
                        average_pulse,

                    "detections":
                        detection_results
                }


                mqtt_result = (
                    mqtt.publish_mission_result(
                        mission_data
                    )
                )


                if mqtt_result:

                    print(
                        "[MQTT] "
                        "Hasil misi berhasil dikirim."
                    )

                else:

                    print(
                        "[MQTT] "
                        "Hasil misi GAGAL dikirim."
                    )

            except Exception as e:

                print(
                    "[MQTT] "
                    "Gagal mengirim hasil misi:",
                    e
                )


        elif mqtt is not None:

            print()
            print(
                "[MQTT] "
                "Hasil misi tidak dikirim "
                "karena robot belum mencapai "
                "FINISH atau mission belum dimulai."
            )


        else:

            print()
            print(
                "[MQTT] Client tidak tersedia"
            )


        # =================================================
        # FINALISASI VIDEO SETELAH PENGIRIMAN HASIL MQTT
        # =================================================
        if video_writer is not None:
            try:
                video_writer.release()
                video_writer = None

                if mission_completed and video_temp_path and video_final_path:
                    os.replace(video_temp_path, video_final_path)
                    print()
                    print("[VIDEO] Video hasil deteksi berhasil disimpan:")
                    print(video_final_path)
                else:
                    if video_temp_path and os.path.exists(video_temp_path):
                        os.remove(video_temp_path)
                    print("[VIDEO] Video tidak disimpan karena misi tidak mencapai FINISH.")
            except Exception as e:
                print("[VIDEO] Gagal menyelesaikan/menyimpan video:", e)

        # =================================================
        # MOTOR
        # =================================================

        if robot is not None:

            try:

                robot.emergency_stop()

            except Exception as e:

                print(
                    "Motor cleanup error:",
                    e
                )


        # =================================================
        # ENCODER CLEANUP
        # =================================================

        if encoder_started:

            try:

                encoder_cleanup()

            except Exception as e:

                print(
                    "Encoder cleanup error:",
                    e
                )


        # =================================================
        # VIDEO CLEANUP (jika program dihentikan mendadak)
        # =================================================
        if video_writer is not None:
            try:
                video_writer.release()
            except Exception:
                pass

        # =================================================
        # CAMERA
        # =================================================

        if cap is not None:

            try:

                cap.release()

            except Exception as e:

                print(
                    "Camera cleanup error:",
                    e
                )


        # =================================================
        # NCNN
        # =================================================

        if detector is not None:

            try:

                detector.release()

            except Exception as e:

                print(
                    "Detector cleanup error:",
                    e
                )


        # =================================================
        # MQTT DISCONNECT
        # =================================================

        if mqtt is not None:

            try:

                mqtt.disconnect()

            except Exception as e:

                print(
                    "MQTT cleanup error:",
                    e
                )


        # =================================================
        # OPENCV
        # =================================================

        try:

            cv2.destroyAllWindows()

        except Exception:

            pass


        # =================================================
        # AXIS STOPPED
        # =================================================

        print()
        print("========================================")
        print("           AXIS STOPPED")
        print("========================================")


# =========================================================
# PROGRAM START
# =========================================================

def main():
    # Supervisor menjaga proses tetap hidup. Setiap _run_once() selesai
    # (misi finish, STOP, atau fail-safe), resources dibersihkan lalu
    # sistem kembali boot ke mode IDLE dan siap menerima START berikutnya.
    while True:
        try:
            _run_once()
        except KeyboardInterrupt:
            print("CTRL+C: AXIS dihentikan oleh operator.")
            break
        except Exception as exc:
            print("[SUPERVISOR] Siklus AXIS error:", exc)
        print("[SUPERVISOR] Kembali ke IDLE. Menunggu START baru...")
        time.sleep(1.0)


if __name__ == "__main__":
    main()

