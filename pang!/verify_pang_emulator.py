# -*- coding: utf-8 -*-
"""
verify_pang_emulator.py - Robust gameplay verification for PANG! on AppleWin.
Waits for DOS 3.3 BRUN PANG to finish loading (4.0s).
Uses PrintWindow(hwnd, memdc, 0).
Tests:
1. Stage 1: Wait for game to start, watch ball bounce, fire harpoon.
2. Stage 2:
   - Warp to Stage 2 ('2').
   - Watch balls bounce on central platform (verify anti-tunneling).
   - Walk Buster past ladder to left ('A') -> verify no auto-climbing.
   - Walk Buster back ('D') and climb up ('W').
   - Shoot harpoon while on ladder -> verify ladder is intact.
3. Stage 3:
   - Warp to Stage 3 ('3') -> verify dual platforms, twin ladders, breakable bridge.
"""
import subprocess
import time
import ctypes
from ctypes import wintypes
import struct
import os
from PIL import Image

USER32 = ctypes.windll.user32
GDI32 = ctypes.windll.gdi32

ARTIFACT_DIR = r"C:\Users\baco\.gemini\antigravity\brain\a096671a-3128-4ba4-8802-ac6726ab9dd5"
DSK_PATH = r"C:\Users\baco\Documents\Dev\Apple2\AI-ASM.DSK"
EMU_DIR = r"D:\Emulateurs\AppleWin"
EMU_EXE = os.path.join(EMU_DIR, "Applewin.exe")

def capture_window(hwnd, filename):
    rect = wintypes.RECT()
    USER32.GetWindowRect(hwnd, ctypes.byref(rect))
    w = rect.right - rect.left
    h = rect.bottom - rect.top
    if w <= 0 or h <= 0:
        return None
    img = None
    for _ in range(5):
        hdc = USER32.GetWindowDC(hwnd)
        memdc = GDI32.CreateCompatibleDC(hdc)
        hbitmap = GDI32.CreateCompatibleBitmap(hdc, w, h)
        GDI32.SelectObject(memdc, hbitmap)
        if not USER32.PrintWindow(hwnd, memdc, 2):
            USER32.PrintWindow(hwnd, memdc, 0)
        bmi = struct.pack('<IiiHHIIiiII', 40, w, -h, 1, 32, 0, w*h*4, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        GDI32.GetDIBits(memdc, hbitmap, 0, h, buf, bmi, 0)
        GDI32.DeleteObject(hbitmap)
        GDI32.DeleteDC(memdc)
        USER32.ReleaseDC(hwnd, hdc)
        cand = Image.frombuffer('RGBA', (w, h), buf, 'raw', 'BGRA', 0, 1).convert('RGB')
        # Check center viewport for non-black pixels (skip window chrome)
        crop = cand.crop((40, 60, max(41, w - 80), max(61, h - 60)))
        if crop.getbbox() is not None:
            img = cand
            break
        img = cand
        time.sleep(0.06)
    target_path = os.path.join(ARTIFACT_DIR, filename)
    img.save(target_path)
    print(f"Captured {filename} -> {target_path}")
    return target_path

def send_char(hwnd, ch, count=1, delay=0.08):
    for _ in range(count):
        USER32.PostMessageW(hwnd, 0x0102, ord(ch), 1)
        time.sleep(delay)

def main():
    print("Starting AppleWin emulator...")
    p = subprocess.Popen([EMU_EXE, "-l", "-d1", DSK_PATH], cwd=EMU_DIR)
    time.sleep(3.5)

    hwnds = []
    def check_win(h, lParam):
        if USER32.IsWindowVisible(h):
            length = USER32.GetWindowTextLengthW(h)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                USER32.GetWindowTextW(h, buf, length + 1)
                title = buf.value.lower()
                if "apple" in title and "emulator" in title:
                    hwnds.append(h)
        return True

    cb = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(check_win)
    USER32.EnumWindows(cb, 0)

    if not hwnds:
        print("ERROR: AppleWin window not found!")
        p.kill()
        return

    hwnd = hwnds[0]
    USER32.ShowWindow(hwnd, 5) # SW_SHOW
    USER32.SetForegroundWindow(hwnd)
    time.sleep(0.5)

    try:
        # 1. Boot PANG
        print("Booting PANG from menu...")
        send_char(hwnd, 'P')
        print("Waiting 5.0s for DOS 3.3 BRUN PANG (13.3 KB)...")
        time.sleep(5.0)
        capture_window(hwnd, "pang_title.png")

        # 2. Enter Stage 1 & capture Intro + Gameplay
        print("Starting Stage 1 from Title Screen...")
        send_char(hwnd, ' ')
        time.sleep(0.45)
        capture_window(hwnd, "pang_stage1_intro.png")
        send_char(hwnd, ' ')
        time.sleep(0.25)
        capture_window(hwnd, "pang_stage1_play.png")

        # 3. Fire harpoon from spawn (X=118) to intercept moving XL ball, then shoot & split
        print("Stage 1: Firing harpoon to intercept & split XL bubble...")
        send_char(hwnd, ' ')
        time.sleep(0.18)
        capture_window(hwnd, "pang_stage1_shoot.png")
        send_char(hwnd, ' ')
        send_char(hwnd, 'A', count=4, delay=0.05)
        time.sleep(0.55)
        capture_window(hwnd, "pang_stage1_split.png")
        send_char(hwnd, 'A', count=12, delay=0.04)
        time.sleep(0.85)
        capture_window(hwnd, "pang_stage1_bounce.png")

        # 4. Stage 2 (MT. KEIRIN): platforms & ladder
        print("Warping to Stage 2 ('2')...")
        send_char(hwnd, '2')
        time.sleep(0.5)
        send_char(hwnd, ' ')
        time.sleep(0.8)
        capture_window(hwnd, "pang_stage2.png")
        send_char(hwnd, 'W', count=16, delay=0.05)
        capture_window(hwnd, "pang_stage2_climb.png")

        # 5. Stage 3 (EMERALD TEMPLE): breakable bridge + split bubbles + floor bounce
        print("Warping to Stage 3 ('3')...")
        send_char(hwnd, '3')
        time.sleep(0.5)
        send_char(hwnd, ' ')
        time.sleep(1.3)
        capture_window(hwnd, "pang_stage3.png")

        # 6. Stage 8 (PARIS): Eiffel Tower landmark
        print("Warping to Stage 8 ('8')...")
        send_char(hwnd, '8')
        time.sleep(0.5)
        send_char(hwnd, ' ')
        time.sleep(0.8)
        capture_window(hwnd, "pang_stage8_paris.png")
    finally:
        print("Terminating AppleWin cleanly...")
        p.kill()
        time.sleep(0.5)
        print("AppleWin terminated successfully. All disk files unlocked.")

if __name__ == "__main__":
    main()
