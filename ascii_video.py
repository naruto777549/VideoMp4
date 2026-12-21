import json
import os
import shutil
import subprocess
import sys
import time

# ==========================================
# Configuration Constants
# ==========================================
VIDEO_PATH = "eyes.mp4"   # Ya full path dein, jaise "/sdcard/Download/eyes.mp4"
ASCII_CHARS = " .:-=+*#%@"
FPS = 30
CHAR_ASPECT = 0.5         # Terminal font tall hota hai, aspect ratio fix karne ke liye


def get_video_dimensions(path):
    """ffprobe se video ki width aur height nikalta hai (mobile rotation ke sath)."""
    cmd = [
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height:stream_tags=rotate:stream_side_data=rotation",
        "-of", "json",
        path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print("Error: Video open nahi ho pa rahi. Path ya file check karein.")
        sys.exit(1)

    info = json.loads(result.stdout)
    if not info.get("streams"):
        print("Error: Is file mein koi video stream nahi mili.")
        sys.exit(1)

    stream = info["streams"][0]
    width = int(stream["width"])
    height = int(stream["height"])

    # Phone se shoot hui vertical reels ki rotation handle karein
    rotation = 0
    tags = stream.get("tags", {})
    if "rotate" in tags:
        rotation = int(float(tags["rotate"]))
    for side in stream.get("side_data_list", []):
        if "rotation" in side:
            rotation = int(float(side["rotation"]))

    if abs(rotation) in (90, 270):
        width, height = height, width

    return width, height


def read_exact(stream, size):
    """Pipe se poora ek frame read karne ke liye helper function."""
    buf = bytearray()
    while len(buf) < size:
        chunk = stream.read(size - len(buf))
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf)


def load_video_frames(path):
    """
    FFmpeg se frames grayscale mein resize karke load karta hai,
    contrast fix karta hai (flickering rokne ke liye), aur ASCII frames banata hai.
    """
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("Error: ffmpeg install nahi hai. Pehle 'pkg install ffmpeg' chalayein.")
        sys.exit(1)

    if not os.path.exists(path):
        print(f"Error: File nahi mili -> {path}")
        sys.exit(1)

    # Video dimensions aur Termux terminal size check karein
    vid_w, vid_h = get_video_dimensions(path)
    term_cols, term_rows = shutil.get_terminal_size((80, 24))

    max_cols = max(10, term_cols - 1)
    max_rows = max(10, term_rows - 1)

    # Screen mein perfectly fit hone ke liye cols aur rows calculate karein
    aspect_ratio = vid_h / vid_w
    cols = max_cols
    rows = int(aspect_ratio * cols * CHAR_ASPECT)

    if rows > max_rows:
        rows = max_rows
        cols = max(1, int(rows / (aspect_ratio * CHAR_ASPECT)))

    # FFmpeg se 30 FPS grayscale raw frames extract karein
    cmd = [
        "ffmpeg", "-v", "error",
        "-i", path,
        "-vf", f"fps={FPS},scale={cols}:{rows}:flags=area,format=gray",
        "-f", "rawvideo",
        "-pix_fmt", "gray",
        "pipe:1",
    ]

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    frame_size = cols * rows
    raw_frames = []

    while True:
        frame = read_exact(proc.stdout, frame_size)
        if len(frame) < frame_size:
            break
        raw_frames.append(frame)

    proc.wait()

    if not raw_frames:
        print("Error: Video se koi frame load nahi hua.")
        sys.exit(1)

    # Poori video ka 5th aur 95th percentile nikalna (fixed contrast, no flicker)
    all_bytes = b"".join(raw_frames)
    hist = [all_bytes.count(v) for v in range(256)]
    total_pixels = len(all_bytes)

    lo_target = total_pixels * 0.05
    hi_target = total_pixels * 0.95

    cumulative = 0
    lo, hi = 0, 255
    found_lo = False

    for val, count in enumerate(hist):
        cumulative += count
        if not found_lo and cumulative >= lo_target:
            lo = val
            found_lo = True
        if cumulative >= hi_target:
            hi = val
            break

    if hi <= lo:
        hi = lo + 1

    # Fast conversion ke liye 256-entry lookup table banayein
    max_idx = len(ASCII_CHARS) - 1
    lut_chars = []
    for val in range(256):
        norm = (val - lo) / (hi - lo)
        if norm < 0.0:
            norm = 0.0
        elif norm > 1.0:
            norm = 1.0
        lut_chars.append(ASCII_CHARS[int(norm * max_idx)])

    table = "".join(lut_chars).encode("ascii")

    # Screen ke beech mein center karne ke liye padding
    left_pad = " " * max(0, (max_cols - cols) // 2)

    # Har frame ko ready-to-print string mein convert karein
    ascii_frames = []
    for frame in raw_frames:
        mapped = frame.translate(table).decode("ascii")
        lines = [left_pad + mapped[i:i + cols] for i in range(0, frame_size, cols)]
        # \033[H cursor ko top-left pe le jata hai bina screen blink kiye
        ascii_frames.append("\033[H" + "\n".join(lines))

    return ascii_frames


def main():
    print("Video load aur process ho rahi hai, thoda wait karein...")
    ascii_frames = load_video_frames(VIDEO_PATH)

    frame_duration = 1.0 / FPS

    # Screen clear karein aur cursor hide karein
    sys.stdout.write("\033[2J\033[?25l")
    sys.stdout.flush()

    try:
        next_time = time.perf_counter()
        # Video forever loop mein play karein
        while True:
            for frame in ascii_frames:
                sys.stdout.write(frame)
                sys.stdout.flush()

                next_time += frame_duration
                sleep_time = next_time - time.perf_counter()
                if sleep_time > 0:
                    time.sleep(sleep_time)
                else:
                    next_time = time.perf_counter()
    except KeyboardInterrupt:
        pass
    finally:
        # Band karne par cursor aur terminal colors wapas normal karein
        sys.stdout.write("\033[?25h\033[0m\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
