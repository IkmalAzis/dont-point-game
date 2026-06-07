import cv2
import mediapipe as mp
import random
import time
import math
import pygame
import sys
import os

# Optional numpy for synthesized sound effects (graceful fallback if missing)
try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

# ──────────────────────────────────────────────────────────────────────────
# OpenCV / MediaPipe Setup
# ──────────────────────────────────────────────────────────────────────────
mp_face_mesh = mp.solutions.face_mesh
face_mesh = mp_face_mesh.FaceMesh(static_image_mode=False, max_num_faces=1)
directions = ["left", "right", "up", "down"]
opposite = {"left": "right", "right": "left", "up": "down", "down": "up"}

# ──────────────────────────────────────────────────────────────────────────
# Pygame Setup
# ──────────────────────────────────────────────────────────────────────────
pygame.init()
try:
    pygame.mixer.init(frequency=44100, size=-16, channels=2)
except Exception:
    pass

try:
    pygame.mixer.music.load("music/bg_music.mp3")
    pygame.mixer.music.set_volume(0.4)
    pygame.mixer.music.play(-1)
except Exception:
    pass

# ── Display mode ──────────────────────────────────────────────────────────
# Set this to False when you want to record the screen (Game Bar / ScreenToGif
# can deadlock against a fullscreen pygame surface). Set back to True to play.
FULLSCREEN = True
WINDOWED_SIZE = (1280, 720)   # used only when FULLSCREEN = False

if FULLSCREEN:
    # (0, 0) lets pygame use the real desktop resolution so the surface fills
    # the whole screen — avoids the black bar on the right.
    screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
else:
    screen = pygame.display.set_mode(WINDOWED_SIZE)
screen_width, screen_height = screen.get_size()
pygame.display.set_caption("Don't Point!")
clock = pygame.time.Clock()

# ──────────────────────────────────────────────────────────────────────────
# Theme / Palette
# ──────────────────────────────────────────────────────────────────────────
BG_TOP      = (30, 34, 54)      # deep navy
BG_BOTTOM   = (18, 20, 34)
PANEL       = (44, 49, 74)
PANEL_LIGHT = (58, 64, 96)
TEXT        = (235, 238, 248)
MUTED       = (150, 158, 184)
ACCENT      = (88, 166, 255)    # blue
GREEN       = (80, 210, 130)
ORANGE      = (255, 168, 64)
RED         = (244, 90, 90)
GOLD        = (255, 205, 90)

def font(size, bold=True):
    # Try a nicer font, fall back to Arial / default
    for name in ("Poppins", "Segoe UI", "Helvetica", "Arial"):
        try:
            f = pygame.font.SysFont(name, size, bold=bold)
            if f:
                return f
        except Exception:
            continue
    return pygame.font.Font(None, size)

F_HUGE   = font(96)
F_LARGE  = font(64)
F_MED    = font(34)
F_SMALL  = font(26)
F_TINY   = font(20, bold=False)

# Larger fonts used during gameplay (roughly double the menu sizes)
F_GAME_MODE = font(56)   # current-mode label
F_GAME_BIG  = font(64)   # instruction / score / combo
F_GAME_NUM  = font(52)   # timer number (kept inside the ring)

# ──────────────────────────────────────────────────────────────────────────
# Sound effects (synthesized — no audio files needed)
# ──────────────────────────────────────────────────────────────────────────
def make_tone(freq, ms, volume=0.35, shape="sine"):
    if not HAS_NUMPY:
        return None
    try:
        rate = 44100
        n = int(rate * ms / 1000)
        t = np.linspace(0, ms / 1000, n, False)
        if shape == "square":
            wave = np.sign(np.sin(freq * 2 * np.pi * t))
        else:
            wave = np.sin(freq * 2 * np.pi * t)
        env = np.ones(n)
        fade = max(1, int(n * 0.15))
        env[:fade] = np.linspace(0, 1, fade)
        env[-fade:] = np.linspace(1, 0, fade)
        audio = (wave * env * volume * 32767).astype(np.int16)
        stereo = np.column_stack((audio, audio))
        return pygame.sndarray.make_sound(np.ascontiguousarray(stereo))
    except Exception:
        return None

SND_CORRECT = make_tone(880, 140)
SND_WRONG   = make_tone(180, 260, shape="square")
SND_TICK    = make_tone(1200, 40, volume=0.15)

def play(snd):
    if snd:
        try:
            snd.play()
        except Exception:
            pass

# ──────────────────────────────────────────────────────────────────────────
# Drawing helpers
# ──────────────────────────────────────────────────────────────────────────
_grad_cache = None
def draw_background(surf):
    """Vertical gradient, cached for performance."""
    global _grad_cache
    if _grad_cache is None:
        _grad_cache = pygame.Surface((1, screen_height))
        for y in range(screen_height):
            r = y / max(1, screen_height - 1)
            col = [int(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * r) for i in range(3)]
            _grad_cache.set_at((0, y), col)
        _grad_cache = pygame.transform.scale(_grad_cache, (screen_width, screen_height))
    surf.blit(_grad_cache, (0, 0))

def draw_panel(surf, rect, color=PANEL, radius=24, shadow=True):
    if shadow:
        sh = pygame.Rect(rect.x, rect.y + 6, rect.width, rect.height)
        s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        pygame.draw.rect(s, (0, 0, 0, 70), s.get_rect(), border_radius=radius)
        surf.blit(s, (sh.x, sh.y))
    pygame.draw.rect(surf, color, rect, border_radius=radius)

def text(surf, string, fnt, color, center=None, topleft=None):
    img = fnt.render(string, True, color)
    rect = img.get_rect()
    if center:
        rect.center = center
    elif topleft:
        rect.topleft = topleft
    surf.blit(img, rect)
    return rect

def draw_timer_ring(surf, cx, cy, radius, fraction):
    """Clean circular countdown ring (no center fill, no stray text)."""
    if fraction > 0.5:
        col = GREEN
    elif fraction > 0.25:
        col = ORANGE
    else:
        col = RED
    width = 12
    # background track (full thin ring)
    track_pts = [(cx + radius * math.cos(2 * math.pi * i / 80),
                  cy + radius * math.sin(2 * math.pi * i / 80)) for i in range(81)]
    pygame.draw.lines(surf, PANEL_LIGHT, True, track_pts, width)
    # progress arc, drawn clockwise from the top
    if fraction > 0:
        start = -math.pi / 2
        end = start + fraction * 2 * math.pi
        steps = max(2, int(80 * fraction))
        arc_pts = [(cx + radius * math.cos(start + (end - start) * i / steps),
                    cy + radius * math.sin(start + (end - start) * i / steps))
                   for i in range(steps + 1)]
        if len(arc_pts) >= 2:
            pygame.draw.lines(surf, col, False, arc_pts, width)

def draw_hearts(surf, x, y, lives, total=3):
    """Strike indicator as hearts (filled = lives left)."""
    size = 26
    gap = 38
    for i in range(total):
        cx = x + i * gap
        filled = i < lives
        col = RED if filled else PANEL_LIGHT
        # simple heart from two circles + triangle
        pygame.draw.circle(surf, col, (cx - 6, y), 8)
        pygame.draw.circle(surf, col, (cx + 6, y), 8)
        pygame.draw.polygon(surf, col, [(cx - 13, y + 3), (cx + 13, y + 3), (cx, y + 18)])

class Button:
    def __init__(self, rect, label, base, hover, txt_col=TEXT):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.base = base
        self.hover = hover
        self.txt_col = txt_col

    def draw(self, surf, mouse):
        over = self.rect.collidepoint(mouse)
        col = self.hover if over else self.base
        r = self.rect.inflate(8, 8) if over else self.rect
        draw_panel(surf, r, color=col, radius=14)
        text(surf, self.label, F_MED, self.txt_col, center=r.center)

    def clicked(self, pos):
        return self.rect.collidepoint(pos)

# ──────────────────────────────────────────────────────────────────────────
# Assets
# ──────────────────────────────────────────────────────────────────────────
def load_and_resize(path, size=(380, 380)):
    return pygame.transform.scale(pygame.image.load(path).convert_alpha(), size)

def load_and_resize_keep_ratio(path, max_w, max_h):
    img = pygame.image.load(path).convert_alpha()
    w, h = img.get_size()
    scale = min(max_w / w, max_h / h)
    return pygame.transform.scale(img, (int(w * scale), int(h * scale)))

try:
    hand_images = {d: load_and_resize(f"hand_images/{d}.png") for d in directions}
except Exception:
    hand_images = {}

try:
    start_logo = load_and_resize_keep_ratio("assets/start_logo2.png", 640, 300)
except Exception:
    start_logo = None

# ──────────────────────────────────────────────────────────────────────────
# Leaderboard utils (unchanged logic)
# ──────────────────────────────────────────────────────────────────────────
LB_FILE = "leaderboard.txt"

def read_leaderboard():
    if not os.path.exists(LB_FILE):
        return []
    entries = []
    with open(LB_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            sep = ":" if ":" in line else ","
            try:
                name, sc = line.split(sep, 1)
                entries.append((name, int(sc)))
            except Exception:
                pass
    entries.sort(key=lambda x: x[1], reverse=True)
    return entries

def write_leaderboard(entries):
    entries.sort(key=lambda x: x[1], reverse=True)
    entries = entries[:5]
    with open(LB_FILE, "w", encoding="utf-8") as f:
        for name, sc in entries:
            f.write(f"{name}:{sc}\n")

def qualifies_for_top5(score, entries):
    if score <= 0:
        return False
    if len(entries) < 5:
        return True
    return score > entries[4][1]

# ──────────────────────────────────────────────────────────────────────────
# Screens
# ──────────────────────────────────────────────────────────────────────────
def name_input_prompt(score):
    name = ""
    box = pygame.Rect(screen_width // 2 - 220, screen_height // 2 - 10, 440, 70)
    blink = 0
    while True:
        draw_background(screen)
        text(screen, "NEW HIGH SCORE!", F_LARGE, GOLD, center=(screen_width // 2, screen_height // 2 - 160))
        text(screen, f"You scored {score} — enter your name:", F_SMALL, TEXT,
             center=(screen_width // 2, screen_height // 2 - 90))
        draw_panel(screen, box, color=PANEL, radius=14)
        pygame.draw.rect(screen, ACCENT, box, 3, border_radius=14)
        caret = "|" if (blink // 20) % 2 == 0 else " "
        text(screen, name + caret, F_MED, TEXT, center=box.center)
        text(screen, "Press ENTER to save", F_TINY, MUTED,
             center=(screen_width // 2, box.bottom + 40))
        pygame.display.flip()
        blink += 1
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_RETURN:
                    return name.strip() or "Player"
                elif event.key == pygame.K_BACKSPACE:
                    name = name[:-1]
                elif len(name) < 15 and event.unicode.isprintable():
                    name += event.unicode
        clock.tick(60)

def show_leaderboard_screen(highlight=None):
    entries = read_leaderboard()[:5]
    SILVER = (200, 205, 218)
    BRONZE = (210, 150, 100)
    rank_colors = {0: GOLD, 1: SILVER, 2: BRONZE}
    panel_w, panel_h = 680, 460
    panel = pygame.Rect(screen_width // 2 - panel_w // 2,
                        (screen_height - panel_h) // 2 + 30, panel_w, panel_h)
    while True:
        draw_background(screen)
        text(screen, "LEADERBOARD", F_LARGE, ACCENT,
             center=(screen_width // 2, panel.top - 70))
        draw_panel(screen, panel)
        # vertically centre the rows inside the panel
        line_gap = 70
        block_h = max(0, len(entries) - 1) * line_gap
        y0 = panel.centery - block_h // 2
        medals = ["#1", "#2", "#3", "#4", "#5"]
        for i, (n, s) in enumerate(entries):
            is_hl = highlight and n == highlight[0] and s == highlight[1]
            col = rank_colors.get(i, GOLD if is_hl else TEXT)
            y = y0 + i * line_gap
            text(screen, medals[i], F_MED, col, topleft=(panel.x + 50, y - 18))
            text(screen, n, F_MED, col, topleft=(panel.x + 160, y - 18))
            text(screen, str(s), F_MED, col, center=(panel.right - 90, y))
        text(screen, "Click anywhere to return to menu", F_TINY, MUTED,
             center=(screen_width // 2, panel.bottom + 60))
        pygame.display.flip()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.MOUSEBUTTONDOWN:
                return
        clock.tick(60)

def show_start_menu():
    modes = [("Normal · 5s", GREEN), ("Hard · 3s", ORANGE),
             ("Insane · 1s", RED), ("Nightmare · 0.5s", GOLD)]
    cy = screen_height // 2
    # buttons sit a balanced distance below the mode chips
    start_btn = Button((screen_width // 2 - 300, cy + 220, 270, 80),
                       "START GAME", ACCENT, (120, 185, 255))
    quit_btn = Button((screen_width // 2 + 30, cy + 220, 270, 80),
                      "QUIT GAME", RED, (255, 120, 120))
    while True:
        draw_background(screen)
        mouse = pygame.mouse.get_pos()

        # ── logo / title block (anchored by its BOTTOM, so it never overlaps the tagline) ──
        logo_bottom = cy - 40   # sits comfortably above the tagline
        if start_logo:
            screen.blit(start_logo, (screen_width // 2 - start_logo.get_width() // 2,
                                     logo_bottom - start_logo.get_height()))
        else:
            text(screen, "DON'T POINT!", F_HUGE, TEXT, center=(screen_width // 2, cy - 110))

        # ── tagline (tight under the logo) ──
        text(screen, "A reflex game — look the OPPOSITE way the hand points.",
             F_SMALL, TEXT, center=(screen_width // 2, cy + 30))
        text(screen, "Move your head before the timer runs out. 3 strikes and you're out.",
             F_TINY, MUTED, center=(screen_width // 2, cy + 70))

        # ── mode chips (evenly spaced row, centred) ──
        chip_y = cy + 120
        rendered = [F_SMALL.render(m, True, c) for m, c in modes]
        widths = [r.get_width() + 44 for r in rendered]
        total_w = sum(widths) + 18 * (len(widths) - 1)
        x = screen_width // 2 - total_w // 2
        for (m, c), w in zip(modes, widths):
            chip = pygame.Rect(x, chip_y, w, 52)
            draw_panel(screen, chip, color=PANEL, radius=26, shadow=False)
            text(screen, m, F_SMALL, c, center=chip.center)
            x += w + 18

        start_btn.draw(screen, mouse)
        quit_btn.draw(screen, mouse)
        pygame.display.flip()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.MOUSEBUTTONDOWN:
                if start_btn.clicked(event.pos):
                    return
                if quit_btn.clicked(event.pos):
                    pygame.quit(); sys.exit()
        clock.tick(60)

# ──────────────────────────────────────────────────────────────────────────
# Direction detection (unchanged — this works)
# ──────────────────────────────────────────────────────────────────────────
def detect_direction(landmarks, w, h):
    left_cheek = landmarks[234]; right_cheek = landmarks[454]
    chin = landmarks[152]; forehead = landmarks[10]; nose = landmarks[1]
    x_left = int(left_cheek.x * w); x_right = int(right_cheek.x * w)
    y_chin = int(chin.y * h); y_forehead = int(forehead.y * h)
    x_nose = int(nose.x * w); y_nose = int(nose.y * h)
    delta_x = x_right - x_left
    delta_y = y_chin - y_forehead
    center_x = (x_right + x_left) // 2
    center_y = (y_chin + y_forehead) // 2
    offset_x = x_nose - center_x
    offset_y = y_nose - center_y
    if offset_x > delta_x * 0.2:
        return "right"
    elif offset_x < -delta_x * 0.2:
        return "left"
    elif offset_y > delta_y * 0.25:
        return "down"
    elif offset_y < -delta_y * 0.10:
        return "up"
    return "center"

def round_countdown():
    for n in ["3", "2", "1", "GO!"]:
        for frame in range(20):
            draw_background(screen)
            scale = 1 + frame / 25
            f = font(int(120 * scale))
            text(screen, n, f, GOLD if n == "GO!" else TEXT,
                 center=(screen_width // 2, screen_height // 2))
            pygame.display.flip()
            clock.tick(60)
        play(SND_TICK)

def flash_overlay(color, alpha):
    s = pygame.Surface((screen_width, screen_height), pygame.SRCALPHA)
    s.fill((*color, alpha))
    screen.blit(s, (0, 0))

def wait_for_center(cap, stable_needed=5, timeout=8.0):
    """Arming gate: hold the round until the player's head is genuinely
    centred (neutral) and stable for a few frames. This stops a leftover
    head position from the previous round being submitted instantly.

    If the player is ALREADY straight, the gate stays invisible and passes
    through silently (no annoying split-second flash). The 'face forward'
    screen only appears when the player actually needs to recentre.
    Returns 'ok' to proceed, or 'quit' if the player quits."""
    centered = 0
    noncenter = 0
    show_gate = False          # only flips on once the player clearly needs to recentre
    t0 = time.time()
    while True:
        ret, frame = cap.read()
        if not ret:
            continue
        frame = cv2.flip(frame, 1)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = face_mesh.process(rgb)

        face_found = False
        is_center = False
        if results.multi_face_landmarks:
            face_found = True
            lm = results.multi_face_landmarks[0].landmark
            is_center = detect_direction(lm, frame.shape[1], frame.shape[0]) == "center"

        if is_center:
            centered += 1
            noncenter = 0
        else:
            noncenter += 1
            centered = 0

        # Already straight and stable -> proceed without ever drawing the gate.
        if centered >= stable_needed:
            return "ok"
        if time.time() - t0 > timeout:   # never hang
            return "ok"

        # Reveal the gate only once it's clear the player needs to recentre
        # (a couple of non-centre frames, or no face). Avoids a 1-frame flash.
        if (not face_found) or noncenter >= 3:
            show_gate = True

        if show_gate:
            progress = min(1.0, centered / stable_needed)
            draw_background(screen)
            if not face_found:
                msg, col = "No face detected — sit in view", RED
            elif is_center:
                msg, col = "Hold it…", GREEN
            else:
                msg, col = "Face forward — straighten your head", ORANGE
            text(screen, "GET READY", F_GAME_MODE, ACCENT,
                 center=(screen_width // 2, screen_height // 2 - 240))
            text(screen, msg, F_GAME_BIG, col,
                 center=(screen_width // 2, screen_height // 2 - 160))
            ring_cx, ring_cy = screen_width // 2, screen_height // 2 - 10
            draw_timer_ring(screen, ring_cx, ring_cy, 90, progress)
            cam_w, cam_h = 360, 270
            preview = cv2.resize(frame, (cam_w, cam_h))
            preview = cv2.cvtColor(preview, cv2.COLOR_BGR2RGB)
            cam_surf = pygame.surfarray.make_surface(preview.swapaxes(0, 1))
            prect = pygame.Rect(screen_width // 2 - cam_w // 2, screen_height // 2 + 140, cam_w, cam_h)
            draw_panel(screen, prect.inflate(14, 14), color=PANEL, radius=14, shadow=True)
            screen.blit(cam_surf, prect.topleft)
            pygame.display.flip()

        clock.tick(60)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return "quit"
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_p, pygame.K_ESCAPE):
                pause_menu()

# ──────────────────────────────────────────────────────────────────────────
# Main game loop
# ──────────────────────────────────────────────────────────────────────────
def run_round(cap, round_num, score, lives, combo):
    if round_num >= 16:
        duration, mode_text, mode_col = 0.5, "NIGHTMARE", GOLD
    elif round_num >= 11:
        duration, mode_text, mode_col = 1, "INSANE", RED
    elif round_num >= 6:
        duration, mode_text, mode_col = 3, "HARD", ORANGE
    else:
        duration, mode_text, mode_col = 5, "NORMAL", GREEN

    target = random.choice(directions)

    # Arm the round only after the player has returned to a neutral, centred pose.
    if wait_for_center(cap) == "quit":
        return "quit", score, lives, combo

    start_time = time.time()
    moved = False
    result = ""
    last_frame = None

    while time.time() - start_time < duration:
        remaining = max(0, duration - (time.time() - start_time))
        fraction = remaining / duration
        ret, frame = cap.read()
        if not ret:
            continue
        frame = cv2.flip(frame, 1)
        last_frame = frame
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = face_mesh.process(rgb)

        detected = "center"
        if results.multi_face_landmarks:
            landmarks = results.multi_face_landmarks[0].landmark
            detected = detect_direction(landmarks, frame.shape[1], frame.shape[0])
            if detected != "center":
                moved = True
                if detected == opposite[target]:
                    result = "Correct!"
                else:
                    result = "Wrong!"
                break

        # ── Draw playfield ──
        draw_background(screen)
        # top HUD — current mode (large)
        text(screen, mode_text, F_GAME_MODE, mode_col, center=(screen_width // 2, 70))
        # timer ring (top-left, enlarged to fit the bigger number)
        ring_cx, ring_cy = 130, 130
        draw_timer_ring(screen, ring_cx, ring_cy, 80, fraction)
        text(screen, f"{remaining:.1f}", F_GAME_NUM,
             GREEN if fraction > 0.5 else (ORANGE if fraction > 0.25 else RED),
             center=(ring_cx, ring_cy))
        # hand prompt (vertically centred, instruction below)
        if target in hand_images:
            img = hand_images[target]
            screen.blit(img, (screen_width // 2 - img.get_width() // 2,
                              screen_height // 2 - img.get_height() // 2 - 60))
        text(screen, "Look the OPPOSITE way", F_GAME_BIG, TEXT,
             center=(screen_width // 2, screen_height // 2 + 220))
        # score + combo
        text(screen, f"Score  {score}", F_GAME_BIG, TEXT, topleft=(50, screen_height - 90))
        if combo >= 2:
            text(screen, f"COMBO x{combo}", F_GAME_BIG, GOLD,
                 center=(screen_width // 2, screen_height - 60))
        # hearts (top-right)
        draw_hearts(screen, screen_width - 180, 50, lives)
        # camera preview (larger)
        cam_w, cam_h = 320, 240
        preview = cv2.resize(frame, (cam_w, cam_h))
        preview = cv2.cvtColor(preview, cv2.COLOR_BGR2RGB)
        cam_surf = pygame.surfarray.make_surface(preview.swapaxes(0, 1))
        prect = pygame.Rect(screen_width - cam_w - 40, screen_height - cam_h - 40, cam_w, cam_h)
        draw_panel(screen, prect.inflate(14, 14), color=PANEL, radius=14, shadow=True)
        screen.blit(cam_surf, prect.topleft)

        pygame.display.flip()
        clock.tick(60)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return "quit", score, lives, combo
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_p, pygame.K_ESCAPE):
                pause_menu()

    if not moved:
        result = "Too slow!"

    # ── Resolve + feedback ──
    if result == "Correct!":
        combo += 1
        gained = 100 * combo
        score += gained
        play(SND_CORRECT)
        feedback(last_frame, target, "Correct!", GREEN, f"+{gained}", combo)
    else:
        combo = 0
        lives -= 1
        play(SND_WRONG)
        feedback(last_frame, target, result, RED, "", combo)

    return "continue", score, lives, combo

def feedback(frame, target, msg, color, gain, combo):
    """Animated result: colour flash fading out + floating score to the right."""
    for i in range(28):
        draw_background(screen)
        img_cx = screen_width // 2
        img_top = screen_height // 2 - 60
        if target in hand_images:
            img = hand_images[target]
            img_cx = screen_width // 2
            img_top = screen_height // 2 - img.get_height() // 2 - 60
            screen.blit(img, (img_cx - img.get_width() // 2, img_top))
        text(screen, msg, F_GAME_BIG, color, center=(screen_width // 2, screen_height // 2 + 220))
        if gain:
            rise = i * 2
            # placed to the RIGHT of the hand image so it never overlaps
            gx = screen_width // 2 + 320
            text(screen, gain, F_GAME_BIG, GOLD,
                 center=(gx, screen_height // 2 - 40 - rise))
        flash_overlay(color, max(0, 90 - i * 4))
        pygame.display.flip()
        clock.tick(60)

def pause_menu():
    while True:
        flash_overlay((0, 0, 0), 160)
        text(screen, "PAUSED", F_HUGE, TEXT, center=(screen_width // 2, screen_height // 2 - 40))
        text(screen, "Press P or ESC to resume", F_SMALL, MUTED,
             center=(screen_width // 2, screen_height // 2 + 40))
        pygame.display.flip()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_p, pygame.K_ESCAPE):
                return
        clock.tick(30)

def main():
    while True:
        show_start_menu()
        score, round_num, lives, combo = 0, 1, 3, 0
        cap = cv2.VideoCapture(0)

        # calibration / get-ready
        round_countdown()

        while lives > 0 and cap.isOpened():
            # round intro
            draw_background(screen)
            text(screen, f"ROUND {round_num}", F_LARGE, ACCENT,
                 center=(screen_width // 2, screen_height // 2 - 30))
            text(screen, "Get Ready!", F_SMALL, MUTED,
                 center=(screen_width // 2, screen_height // 2 + 40))
            pygame.display.flip()
            pygame.time.wait(1200)

            status, score, lives, combo = run_round(cap, round_num, score, lives, combo)
            if status == "quit":
                break
            round_num += 1

        cap.release()
        cv2.destroyAllWindows()

        entries = read_leaderboard()
        if qualifies_for_top5(score, entries):
            name = name_input_prompt(score)
            entries.append((name, score))
            write_leaderboard(entries)
            show_leaderboard_screen(highlight=(name, score))
        else:
            show_leaderboard_screen()

if __name__ == "__main__":
    main()