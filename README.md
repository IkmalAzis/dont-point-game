# Don't Point! — AI Reflex Game

A webcam-based reflex game built with **Python**, **MediaPipe**, **OpenCV**, and **Pygame**.
A virtual hand points in a random direction — you have to turn your head the **opposite**
way before the timer runs out. Miss it or move the wrong way and you lose a strike.

<!-- Replace this with your own recording. See "Adding the demo GIF" below. -->
![Gameplay demo](assets/demo.gif)

## Features

- **Real-time head-direction tracking** using MediaPipe FaceMesh (no controller needed)
- **Escalating difficulty** — Normal (5s) → Hard (3s) → Insane (1s) → Nightmare (0.5s)
- **Combo system** — consecutive correct answers multiply your score
- **3-strike system** with heart indicators
- **Arming gate** — each round only starts once your head is back to a neutral position, so a
  leftover pose never gets submitted automatically
- **Top-5 leaderboard** with name entry, saved between sessions
- **Synthesized sound effects** (no audio files required) and pause support

## Tech Stack

| Area | Library |
|------|---------|
| Face tracking | MediaPipe FaceMesh |
| Camera capture | OpenCV |
| Graphics / UI | Pygame |
| Audio (optional) | NumPy (for synthesized tones) |

## How It Works

MediaPipe FaceMesh returns facial landmarks each frame. The game compares the nose position
against the centre of the face (derived from the cheeks, chin and forehead) to classify head
direction as left, right, up, down, or centre. Each round picks a random direction and the
player scores only if they look the *opposite* way within the time limit.

## Installation

Requires **Python 3.9+** and a webcam.

```bash
# 1. Clone the repo
git clone https://github.com/YOUR_USERNAME/dont-point.git
cd dont-point

# 2. (Recommended) create a virtual environment
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run
python main.py
```

## Controls

| Action | Input |
|--------|-------|
| Play | Move your head opposite the pointing hand |
| Pause / resume | `P` or `Esc` |
| Navigate menus | Mouse click |

## Project Structure

```
dont-point/
├── main.py          # Main game
├── requirements.txt
├── README.md
├── hand_images/           # left.png, right.png, up.png, down.png
├── assets/                # start_logo2.png, demo.gif
└── music/                 # bg_music.mp3 (optional)
```

## Adding the Demo GIF

1. Record ~8–10 seconds of gameplay (OBS, ScreenToGif, or your phone).
2. Convert to a GIF (e.g. [ezgif.com](https://ezgif.com/video-to-gif) or ScreenToGif).
3. Save it as `assets/demo.gif` — the README will display it automatically.

## Known Limitations / Future Work

- MediaPipe detection can lag at the shortest durations (0.5s) on slower machines — a threaded
  camera capture would help.
- Optional multiplayer / calibration screen.
- Pose estimation instead of FaceMesh for full-body detection.

## License

Released under the MIT License. See `LICENSE` for details.
