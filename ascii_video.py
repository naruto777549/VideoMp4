import sys
import cv2
import numpy as np
import pygame

# ==========================================
# Configuration Constants
# ==========================================
VIDEO_PATH = "eyes.mp4"
COLS = 180
CELL_W = 6
CELL_H = 10
ASCII_CHARS = " .:-=+*#%@"
FPS = 30


def load_video_frames(path, cols):
    """
    Loads all frames from a video, converts them to grayscale, resizes them
    to match the ASCII character grid, and maps brightness values to character indices.
    """
    # Open the video file
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        print("Error: Could not open video")
        sys.exit(1)

    raw_frames = []
    rows = None

    # Read every frame from the video
    while True:
        ret, frame = cap.read()
        if not ret:
            break

        # Convert frame from BGR (OpenCV default) to grayscale
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # Calculate grid height once using the first frame's dimensions
        # Multiplying by (CELL_W / CELL_H) compensates for tall monospace characters
        if rows is None:
            height, width = gray.shape
            aspect_ratio = height / width
            rows = int(aspect_ratio * cols * (CELL_W / CELL_H))

        # Resize grayscale frame to (cols, rows) using INTER_AREA for clean downscaling
        resized = cv2.resize(gray, (cols, rows), interpolation=cv2.INTER_AREA)

        # Store as float32 for accurate contrast normalization later
        raw_frames.append(resized.astype(np.float32))

    cap.release()

    if not raw_frames:
        print("Error: No frames found in video")
        sys.exit(1)

    # Stack all frames into a single 3D NumPy array (num_frames, rows, cols)
    stack = np.array(raw_frames, dtype=np.float32)

    # Compute a fixed contrast range across the entire video to prevent flickering
    lo = np.percentile(stack, 5)
    hi = np.percentile(stack, 95)

    # Prevent division by zero if the video has uniform brightness
    if hi <= lo:
        hi = lo + 1.0

    # Normalize brightness to [0.0, 1.0] and map to ASCII_CHARS index values
    ascii_frames = []
    max_index = len(ASCII_CHARS) - 1

    for frame in stack:
        normalized = np.clip((frame - lo) / (hi - lo), 0.0, 1.0)
        indices = (normalized * max_index).astype(np.int32)
        ascii_frames.append(indices)

    return ascii_frames, rows


def main():
    """
    Loads the processed ASCII frames and plays them in a looping Pygame window.
    """
    print("Loading and processing video frames...")
    ascii_frames, rows = load_video_frames(VIDEO_PATH, COLS)

    # Initialize Pygame and create the display window
    pygame.init()
    win_w = COLS * CELL_W
    win_h = rows * CELL_H
    screen = pygame.display.set_mode((win_w, win_h))
    pygame.display.set_caption("ASCII Video Player")

    # Colors and monospace font setup
    BLACK = (0, 0, 0)
    WHITE = (255, 255, 255)
    font = pygame.font.SysFont("monospace", 10)

    # Pre-render each ASCII character once into a Surface for fast blitting
    char_surfaces = [
        font.render(char, True, WHITE, BLACK).convert()
        for char in ASCII_CHARS
    ]

    clock = pygame.time.Clock()
    total_frames = len(ascii_frames)
    frame_index = 0
    running = True

    # Main animation loop
    while running:
        # Handle window close button and ESC key
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False

        # Clear the screen to black before drawing the next frame
        screen.fill(BLACK)

        # Convert current NumPy frame to a Python list for faster per-cell iteration
        current_frame = ascii_frames[frame_index].tolist()

        # Draw each character at its corresponding (x, y) grid position
        for row in range(rows):
            y = row * CELL_H
            row_indices = current_frame[row]
            for col in range(COLS):
                char_idx = row_indices[col]
                if char_idx == 0:
                    continue  # Skip spaces since the background is already black
                x = col * CELL_W
                screen.blit(char_surfaces[char_idx], (x, y))

        # Update the display window
        pygame.display.flip()

        # Advance to the next frame and loop back to the start when finished
        frame_index = (frame_index + 1) % total_frames

        # Cap playback speed at 30 FPS
        clock.tick(FPS)

    pygame.quit()


if __name__ == "__main__":
    main()
