import argparse
import socket
import struct
import threading
import time
import cv2
import mss
import numpy as np

# ====== DEFAULT CONFIG ======
# Auto-discovers via mDNS ("airdisplay32.local"), or replace with the exact IP shown on your display
ESP32_IP = "airdisplay32.local"
ESP32_PORT = 8080

WIDTH, HEIGHT = 320, 240
MAX_JPEG_BYTES = 31500
DIFF_THRESHOLD = 14
TARGET_CAPTURE_FPS = 60


class LatestFrameGrabber:
    """Continuously captures the full screen into a single latest-frame slot (no queue buildup)."""

    def __init__(self, monitor_index=1, target_fps=TARGET_CAPTURE_FPS):
        self.monitor_index = monitor_index
        self.target_fps = max(1, target_fps)
        self.lock = threading.Lock()
        self.latest_frame = None
        self.frame_seq = 0
        self.running = False
        self.thread = None

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join(timeout=1.0)

    def get(self):
        with self.lock:
            return self.latest_frame, self.frame_seq

    def _run(self):
        min_interval = 1.0 / self.target_fps
        with mss.mss() as sct:
            idx = self.monitor_index if self.monitor_index < len(sct.monitors) else 1
            region = sct.monitors[idx]

            while self.running:
                t0 = time.perf_counter()
                try:
                    raw = np.asarray(sct.grab(region))
                    # Downscale 4-channel capture FIRST, then drop alpha on tiny 320x240 frame
                    small_bgra = cv2.resize(raw, (WIDTH, HEIGHT), interpolation=cv2.INTER_LINEAR)
                    frame_bgr = np.ascontiguousarray(small_bgra[:, :, :3])

                    with self.lock:
                        self.latest_frame = frame_bgr
                        self.frame_seq += 1
                except Exception:
                    time.sleep(0.05)
                    continue

                elapsed = time.perf_counter() - t0
                if elapsed < min_interval:
                    time.sleep(min_interval - elapsed)


def recv_exact(sock, n):
    data = bytearray()
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            return None
        data.extend(chunk)
    return bytes(data)


def encode_adaptive_jpeg(patch, area_ratio, quality_offset=0):
    """High sharpness for small UI tweaks; compact ultra-fast JPEGs for full-motion video/games."""
    if area_ratio < 0.25:
        quality = 78
    elif area_ratio < 0.65:
        quality = 60
    else:
        quality = 48

    quality = max(25, min(92, quality + quality_offset))

    while True:
        ok, buf = cv2.imencode(".jpg", patch, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        if not ok:
            return None, quality
        jpg_bytes = buf.tobytes()
        if len(jpg_bytes) <= MAX_JPEG_BYTES or quality <= 20:
            return jpg_bytes, quality
        quality -= 10


class AirDisplayStreamer:
    """Reusable zero-lag ACK-synchronized Delta-JPEG streamer (used by CLI and optional GUI)."""

    def __init__(
        self,
        host=ESP32_IP,
        port=ESP32_PORT,
        monitor_index=1,
        diff_threshold=DIFF_THRESHOLD,
        quality_offset=0,
        on_status=None,
        on_stats=None,
    ):
        self.host = host
        self.port = port
        self.monitor_index = monitor_index
        self.diff_threshold = diff_threshold
        self.quality_offset = quality_offset
        self.on_status = on_status
        self.on_stats = on_stats
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def _emit_status(self, msg):
        if self.on_status:
            self.on_status(msg)
        else:
            print(msg)

    def run(self):
        self._stop_event.clear()
        grabber = LatestFrameGrabber(monitor_index=self.monitor_index)
        grabber.start()

        try:
            while not self._stop_event.is_set():
                sock = None
                try:
                    self._emit_status(f"Connecting to AirDisplay32 at {self.host}:{self.port}...")
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    sock.settimeout(5.0)
                    sock.connect((self.host, self.port))
                    sock.settimeout(2.0)
                    self._emit_status("Connected! Streaming full screen live (Ctrl+C to stop)...")

                    prev_frame = None
                    last_sent_seq = -1
                    frames_sent = 0
                    bytes_acc = 0
                    stat_timer = time.perf_counter()

                    while not self._stop_event.is_set():
                        # 1. Wait for ESP32 1-byte ACK (prevents TCP bufferbloat / 5-7s lag)
                        try:
                            ack = recv_exact(sock, 1)
                        except socket.timeout:
                            continue
                        if not ack:
                            raise ConnectionError("ESP32 closed connection.")

                        # 2. Grab the freshest changed frame
                        while not self._stop_event.is_set():
                            curr_frame, seq = grabber.get()
                            if curr_frame is None or seq == last_sent_seq:
                                time.sleep(0.002)
                                continue

                            if prev_frame is None:
                                x1, y1, x2, y2 = 0, 0, WIDTH, HEIGHT
                                break

                            diff = cv2.absdiff(curr_frame, prev_frame)
                            mask = np.any(diff > self.diff_threshold, axis=2)
                            if not np.any(mask):
                                last_sent_seq = seq
                                time.sleep(0.004)
                                continue

                            ys = np.where(mask.any(axis=1))[0]
                            xs = np.where(mask.any(axis=0))[0]

                            # Snap delta region to 16x16 JPEG MCU grid for faster ESP32 decoding
                            x1 = (int(xs[0]) // 16) * 16
                            y1 = (int(ys[0]) // 16) * 16
                            x2 = min(WIDTH, ((int(xs[-1]) + 16) // 16) * 16)
                            y2 = min(HEIGHT, ((int(ys[-1]) + 16) // 16) * 16)
                            break

                        if self._stop_event.is_set():
                            break

                        # 3. Adaptive JPEG compression & single-syscall send
                        patch = curr_frame[y1:y2, x1:x2]
                        area_ratio = ((x2 - x1) * (y2 - y1)) / (WIDTH * HEIGHT)
                        jpg_bytes, q = encode_adaptive_jpeg(patch, area_ratio, self.quality_offset)
                        if not jpg_bytes:
                            continue

                        header = struct.pack("<HHI", x1, y1, len(jpg_bytes))
                        sock.sendall(header + jpg_bytes)

                        if prev_frame is None:
                            prev_frame = curr_frame.copy()
                        else:
                            prev_frame[y1:y2, x1:x2] = patch

                        last_sent_seq = seq
                        frames_sent += 1
                        bytes_acc += len(jpg_bytes)

                        now = time.perf_counter()
                        if now - stat_timer >= 1.0:
                            fps = frames_sent / (now - stat_timer)
                            avg_kb = (bytes_acc / max(1, frames_sent)) / 1024.0
                            region_str = f"{x2 - x1}x{y2 - y1}"
                            if self.on_stats:
                                self.on_stats(fps, avg_kb, q, region_str)
                            else:
                                print(
                                    f"\rLive: {fps:5.1f} FPS | Avg: {avg_kb:4.1f} KB | Q={q} | Region: {region_str}   ",
                                    end="",
                                    flush=True,
                                )
                            frames_sent = 0
                            bytes_acc = 0
                            stat_timer = now

                except KeyboardInterrupt:
                    self._emit_status("\nStopping AirDisplay32...")
                    self._stop_event.set()
                except Exception as e:
                    hint = ""
                    if self.host == "airdisplay32.local":
                        hint = " (Tip: If mDNS is blocked on your router, pass --ip <ESP32_IP> or edit ESP32_IP.)"
                    self._emit_status(f"\nConnection lost ({e}).{hint} Reconnecting in 2s...")
                    time.sleep(2.0)
                finally:
                    if sock:
                        try:
                            sock.close()
                        except Exception:
                            pass
        finally:
            grabber.stop()


def parse_args():
    parser = argparse.ArgumentParser(description="AirDisplay32 v2.0.0 — Zero-Lag Wireless Mini LCD Streamer")
    parser.add_argument("--ip", default=ESP32_IP, help="ESP32 IP address or hostname (default: airdisplay32.local)")
    parser.add_argument("--port", type=int, default=ESP32_PORT, help="TCP port (default: 8080)")
    parser.add_argument("--monitor", type=int, default=1, help="Display index to capture (default: 1 = primary)")
    parser.add_argument("--quality-offset", type=int, default=0, help="JPEG quality offset (-20 to +15)")
    return parser.parse_args()


def main():
    args = parse_args()
    streamer = AirDisplayStreamer(
        host=args.ip,
        port=args.port,
        monitor_index=args.monitor,
        quality_offset=args.quality_offset,
    )
    streamer.run()


if __name__ == "__main__":
    main()
