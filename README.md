# Robot Arm Capture

Desktop app (Python · PySide6 · PySerial · OpenCV) that moves a 6-joint robot arm
through an ESP32 over USB serial and takes a photo at every preset position.

## Run
    run.bat            (creates .venv and installs requirements on first run)

## First-time setup
1. Pick the COM port (ESP32 bridges are marked ★) and baud rate, press **Connect**.
2. Press **Protocol…** and describe YOUR firmware (nothing is assumed):
   - **Move template**, e.g. `{j1:.1f},{j2:.1f},...` using `{j1}`..`{j6}` and `{preset}`
   - **Done pattern**: regex of the reply that means "movement finished"
   - **Error pattern** (optional), **Stop command** (optional), timeout, settle time
   Use the serial monitor at the bottom to send raw text and see what the ESP32 answers.
3. Create presets (J1–J6 + name → *Save as new*), then fill Play 1/2/3 with presets.
4. Connect the camera, choose the photo folder, select Play 1/2/3, press **PLAY**.

## Flow per preset
move command → wait for the ESP32 "done" reply (timeout-protected) → settle →
countdown 4-3-2-1 → CAPTURE! → image saved (`Play1_PresetA_001.jpg`) → next preset.
The robot never receives the next move before the previous photo is saved.

Config (presets, play modes, protocol) is stored in `%APPDATA%\RobotArmCapture\config.json`.

## Tests
    .venv\Scripts\python tests\test_sequencer.py
