import cv2
import time
import ncnn
import numpy as np

from config import (
    PARAM,
    BIN,
    IMG,
    CONF,
    IOU,
    CLASSES,
    IGNORED_CLASSES
)


# =========================================================
# LETTERBOX
# =========================================================

def letterbox(img, size=320):

    h, w = img.shape[:2]

    scale = min(
        size / w,
        size / h
    )

    nw = int(w * scale)
    nh = int(h * scale)

    resized = cv2.resize(
        img,
        (nw, nh)
    )

    canvas = np.full(
        (size, size, 3),
        114,
        dtype=np.uint8
    )

    px = (size - nw) // 2
    py = (size - nh) // 2

    canvas[
        py:py + nh,
        px:px + nw
    ] = resized

    return canvas, scale, px, py


# =========================================================
# DETECTOR
# =========================================================

class AXISDetector:

    def __init__(self):

        self.net = ncnn.Net()

        self.net.load_param(PARAM)
        self.net.load_model(BIN)


    # =====================================================
    # DETECT
    # =====================================================

    def detect(self, frame):

        h, w = frame.shape[:2]

        start = time.time()


        # -------------------------------------------------
        # LETTERBOX
        # -------------------------------------------------

        img, scale, px, py = letterbox(
            frame,
            IMG
        )

        img = cv2.cvtColor(
            img,
            cv2.COLOR_BGR2RGB
        )


        # -------------------------------------------------
        # NCNN INPUT
        # -------------------------------------------------

        mat = ncnn.Mat.from_pixels(
            img,
            ncnn.Mat.PixelType.PIXEL_RGB,
            IMG,
            IMG
        )

        mat.substract_mean_normalize(
            [0, 0, 0],
            [1 / 255, 1 / 255, 1 / 255]
        )


        # -------------------------------------------------
        # INFERENCE
        # -------------------------------------------------

        ex = self.net.create_extractor()

        ex.input(
            "in0",
            mat
        )

        ret, out = ex.extract(
            "out0"
        )

        if ret != 0:

            return []


        # -------------------------------------------------
        # OUTPUT
        # -------------------------------------------------

        pred = np.array(out)

        num_classes = len(CLASSES)
        num_attributes = 4 + num_classes


        # -------------------------------------------------
        # VALIDASI DIMENSI
        # -------------------------------------------------

        if pred.ndim != 2:

            return []


        # -------------------------------------------------
        # NORMALISASI SHAPE
        #
        # YOLO11 NCNN 5 class:
        # (9, 2100)
        #
        # 9 = 4 bbox + 5 class
        # -------------------------------------------------

        if (
            pred.shape[0] != num_attributes
            and
            pred.shape[1] == num_attributes
        ):

            pred = pred.T


        # -------------------------------------------------
        # VALIDASI SHAPE
        # -------------------------------------------------

        if pred.shape[0] != num_attributes:

            return []


        boxes = []
        scores = []
        ids = []


        # -------------------------------------------------
        # POST PROCESSING
        # -------------------------------------------------

        for i in range(
            pred.shape[1]
        ):

            cx = float(
                pred[0, i]
            )

            cy = float(
                pred[1, i]
            )

            bw = float(
                pred[2, i]
            )

            bh = float(
                pred[3, i]
            )


            # ---------------------------------------------
            # CLASS SCORES
            # ---------------------------------------------

            cls_scores = pred[
                4:,
                i
            ]

            cls_id = int(
                np.argmax(
                    cls_scores
                )
            )

            score = float(
                cls_scores[cls_id]
            )


            # ---------------------------------------------
            # CONFIDENCE FILTER
            # ---------------------------------------------

            if score < CONF:

                continue


            # ---------------------------------------------
            # ABAIKAN DAUN SEHAT
            # ---------------------------------------------

            if CLASSES[cls_id] in IGNORED_CLASSES:

                continue


            # ---------------------------------------------
            # CONVERT BOX
            # ---------------------------------------------

            x1 = (
                cx
                - bw / 2
                - px
            ) / scale

            y1 = (
                cy
                - bh / 2
                - py
            ) / scale

            x2 = (
                cx
                + bw / 2
                - px
            ) / scale

            y2 = (
                cy
                + bh / 2
                - py
            ) / scale


            # ---------------------------------------------
            # CLAMP
            # ---------------------------------------------

            x1 = max(
                0,
                int(x1)
            )

            y1 = max(
                0,
                int(y1)
            )

            x2 = min(
                w,
                int(x2)
            )

            y2 = min(
                h,
                int(y2)
            )


            # ---------------------------------------------
            # INVALID BOX
            # ---------------------------------------------

            if (
                x2 <= x1
                or
                y2 <= y1
            ):

                continue


            # ---------------------------------------------
            # SAVE
            # ---------------------------------------------

            boxes.append(
                [
                    x1,
                    y1,
                    x2 - x1,
                    y2 - y1
                ]
            )

            scores.append(
                score
            )

            ids.append(
                cls_id
            )


        # -------------------------------------------------
        # NMS
        # -------------------------------------------------

        detections = []


        if len(boxes) > 0:

            indexes = cv2.dnn.NMSBoxes(
                boxes,
                scores,
                CONF,
                IOU
            )

            if len(indexes) > 0:

                for i in indexes.flatten():

                    x, y, bw, bh = boxes[i]

                    detections.append(
                        {
                            "x": int(x),
                            "y": int(y),
                            "w": int(bw),
                            "h": int(bh),
                            "disease": CLASSES[ids[i]],
                            "confidence": float(scores[i])
                        }
                    )


        # =================================================
        # TIDAK ADA DEBUG PRINT
        #
        # Hasil deteksi tetap dikembalikan ke axis_main.py.
        # =================================================

        return detections


    # =====================================================
    # DRAW
    # =====================================================

    def draw(
        self,
        frame,
        detections,
        elapsed
    ):

        for det in detections:

            x = det["x"]
            y = det["y"]

            bw = det["w"]
            bh = det["h"]

            disease = det["disease"]

            confidence = det["confidence"]


            # -------------------------------------------------
            # WARNA (semua deteksi = penyakit)
            # -------------------------------------------------

            color = (
                0,
                0,
                255
            )


            # -------------------------------------------------
            # BOX
            # -------------------------------------------------

            cv2.rectangle(
                frame,
                (x, y),
                (x + bw, y + bh),
                color,
                2
            )


            # -------------------------------------------------
            # LABEL
            # -------------------------------------------------

            cv2.putText(
                frame,
                f"{disease} {confidence:.2f}",
                (
                    x,
                    max(
                        y - 10,
                        20
                    )
                ),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                color,
                2
            )


        # -------------------------------------------------
        # FPS
        # -------------------------------------------------

        if elapsed > 0:

            fps = 1 / elapsed

        else:

            fps = 0


        # -------------------------------------------------
        # INFERENCE TIME
        # -------------------------------------------------

        cv2.putText(
            frame,
            f"Inference: {elapsed * 1000:.1f} ms",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 0, 0),
            2
        )


        # -------------------------------------------------
        # FPS
        # -------------------------------------------------

        cv2.putText(
            frame,
            f"FPS: {fps:.2f}",
            (20, 70),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 0, 0),
            2
        )


        return frame


    # =====================================================
    # RELEASE
    # =====================================================

    def release(self):

        self.net.clear()
