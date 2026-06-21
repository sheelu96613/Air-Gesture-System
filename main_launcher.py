import cv2
import mediapipe as mp
import time
import sys
import os

# Sub-application imports
import brightness_control
import virtual_mouse
import virtual_painter_on_camera
import virtual_painter_white_canvas
import volume_control
import virtual_keyboard

# ==========================================
# CONFIGURATION
# ==========================================
APP_MAP = {
    0: {"name": "Brightness Control", "module": brightness_control},
    1: {"name": "Virtual Mouse",      "module": virtual_mouse},
    2: {"name": "Painter (Camera)",   "module": virtual_painter_on_camera},
    3: {"name": "Painter (Canvas)",   "module": virtual_painter_white_canvas},
    4: {"name": "Volume Control",     "module": volume_control},
    5: {"name": "Virtual Keyboard",   "module": virtual_keyboard}
}

CONFIDENCE = 0.7
SELECTION_TIME = 2.0 
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 720

# ==========================================
# GESTURE RECOGNITION UTILS
# ==========================================
class HandDetector:
    def __init__(self):
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=1,
            min_detection_confidence=CONFIDENCE,
            min_tracking_confidence=CONFIDENCE
        )
        self.mp_draw = mp.solutions.drawing_utils

    def find_hands(self, img, draw=True):
        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        self.results = self.hands.process(img_rgb)
        if self.results.multi_hand_landmarks and draw:
            for hand_lm in self.results.multi_hand_landmarks:
                self.mp_draw.draw_landmarks(img, hand_lm, self.mp_hands.HAND_CONNECTIONS)
        return img

    def count_fingers(self):
        if not self.results.multi_hand_landmarks:
            return -1
        
        hand_lm = self.results.multi_hand_landmarks[0]
        lm_list = []
        for id, lm in enumerate(hand_lm.landmark):
            lm_list.append(lm)
            
        if not lm_list:
            return -1

        fingers = []
        # Thumb
        if lm_list[4].x < lm_list[3].x: fingers.append(1)
        else: fingers.append(0)

        # 4 Fingers
        for id in [8, 12, 16, 20]:
            if lm_list[id].y < lm_list[id - 2].y: fingers.append(1)
            else: fingers.append(0)

        return fingers.count(1)

    def get_index_tip(self, width, height):
        if not self.results.multi_hand_landmarks:
            return None
        lm = self.results.multi_hand_landmarks[0].landmark[8] # Index tip
        return (int(lm.x * width), int(lm.y * height))

# ==========================================
# MAIN LOOP
# ==========================================
def main():
    detector = HandDetector()
    
    selection_start_time = 0
    current_selection = -1
    
    # Shutdown button variables
    shutdown_start_time = 0
    # TOP RIGHT COORDINATES (x1, y1, x2, y2)
    btn_shutdown = [1030, 20, 1250, 90] 

    # Camera Init
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not cap.isOpened(): cap = cv2.VideoCapture(0)
    
    cap.set(3, WINDOW_WIDTH)
    cap.set(4, WINDOW_HEIGHT)

    print("[INFO] Launcher Started.")

    while True:
        success, img = cap.read()
        if not success:
            print("Camera not detected. Retrying...")
            cap.release(); time.sleep(1)
            cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
            continue
        
        img = cv2.flip(img, 1)
        img = cv2.resize(img, (WINDOW_WIDTH, WINDOW_HEIGHT))

        img = detector.find_hands(img)
        finger_count = detector.count_fingers()
        h, w, c = img.shape

        # --- DRAW INTERFACE ---
        # Side Panel
        cv2.rectangle(img, (0, 0), (380, h), (40, 40, 40), -1) 
        cv2.putText(img, "AIR GESTURE OS", (30, 50), cv2.FONT_HERSHEY_DUPLEX, 1.0, (0, 255, 255), 2)
        
        # --- DRAW SHUTDOWN BUTTON (TOP RIGHT) ---
        # Draw Shadow
        cv2.rectangle(img, (btn_shutdown[0]+5, btn_shutdown[1]+5), (btn_shutdown[2]+5, btn_shutdown[3]+5), (20, 20, 20), -1)
        # Draw Button (Red)
        cv2.rectangle(img, (btn_shutdown[0], btn_shutdown[1]), (btn_shutdown[2], btn_shutdown[3]), (0, 0, 200), -1)
        cv2.putText(img, "SHUT DOWN", (btn_shutdown[0]+20, btn_shutdown[1]+45), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)

        # --- LOGIC: ZONING STRATEGY ---
        in_shutdown_zone = False
        
        index_pos = detector.get_index_tip(w, h)
        if index_pos:
            ix, iy = index_pos
            
            # Cursor
            cv2.circle(img, (ix, iy), 12, (0, 255, 255), 2)

            # Check collision with Shutdown Button
            if btn_shutdown[0] < ix < btn_shutdown[2] and btn_shutdown[1] < iy < btn_shutdown[3]:
                # USER IS IN THE ZONE -> DISABLE APP LAUNCHING
                in_shutdown_zone = True 
                
                if shutdown_start_time == 0:
                    shutdown_start_time = time.time()
                
                elapsed = time.time() - shutdown_start_time
                progress = min(elapsed / SELECTION_TIME, 1.0)
                
                # Fill animation
                cv2.rectangle(img, (btn_shutdown[0], btn_shutdown[1]), 
                              (btn_shutdown[0] + int(220 * progress), btn_shutdown[3]), (0, 0, 255), -1)
                cv2.putText(img, "EXITING...", (btn_shutdown[0]+30, btn_shutdown[1]+45), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
                
                if progress >= 1.0:
                    print("[INFO] Shutting down system...")
                    break 
            else:
                shutdown_start_time = 0

        # --- DRAW APP MENU (Only if NOT in shutdown zone) ---
        for count, app_data in APP_MAP.items():
            color = (200, 200, 200)
            thickness = 1
            
            # CRITICAL CHECK: If aiming for shutdown, ignore finger count
            if finger_count == count and not in_shutdown_zone:
                color = (0, 255, 0)
                thickness = 2
                
                if current_selection != count:
                    current_selection = count
                    selection_start_time = time.time()
                
                elapsed = time.time() - selection_start_time
                progress = min(elapsed / SELECTION_TIME, 1.0)
                
                bar_y = 100 + (count * 80) + 45
                cv2.rectangle(img, (30, bar_y), (30 + int(300 * progress), bar_y+5), (0, 255, 0), -1)
                
                if progress >= 1.0:
                    # LAUNCH APP
                    target_module = app_data["module"]
                    print(f"[LAUNCH] Starting {target_module.__name__}...")
                    cap.release(); cv2.destroyAllWindows()
                    
                    try: 
                        target_module.main()
                    except Exception as e: 
                        print(f"[ERROR] Launch failed: {e}")
                    
                    print("[LAUNCH] App closed. Waiting for camera cleanup...")
                    time.sleep(2.0) 
                    
                    # Re-initialize camera for launcher
                    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
                    if not cap.isOpened(): cap = cv2.VideoCapture(0)
                    cap.set(3, WINDOW_WIDTH); cap.set(4, WINDOW_HEIGHT)
                    detector = HandDetector() # Re-init detector might be safer if it holds state
                    selection_start_time = time.time(); current_selection = -1
            else:
                if current_selection == count: current_selection = -1
            
            # Dim text if in shutdown zone to show it's disabled
            text_color = color if not in_shutdown_zone else (100, 100, 100)
            
            y_pos = 100 + (count * 80) + 30
            cv2.putText(img, f"[{count}] {app_data['name']}", (30, y_pos), cv2.FONT_HERSHEY_SIMPLEX, 0.8, text_color, thickness)

        cv2.imshow("Gesture Master Launcher", img)
        if cv2.waitKey(1) & 0xFF == ord('q'): break

    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()