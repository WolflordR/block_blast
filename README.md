# Block Blast Solver

A Pygame helper for Block Blast. Enter an 8×8 board and three pieces manually, or import a phone screenshot to detect them automatically. The solver then shows a placement sequence one step at a time.

## Screenshots

The screenshots below show an imported game board and the three suggested placements in order.

**Step 1:** Place the first piece (blue preview).

![First suggested placement after importing a game screenshot](docs/images/step-1.png)

**Step 2:** Move to the second piece (black preview).

![Second suggested placement](docs/images/step-2.png)

**Step 3:** Move to the third piece (green preview).

![Third suggested placement](docs/images/step-3.png)

## Run locally

Requires Python 3.11 or newer. From the project directory, run:

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install pygame numpy
python main.py
```

On Windows, activate the virtual environment with `venv\Scripts\activate` instead.

## How to use

1. Click cells in the 8×8 board on the left to mark occupied spaces.
2. Click cells in the three 5×5 grids in the middle to enter the available pieces. Click a cell again to clear it.
3. Click **SOLVE** to calculate a placement sequence. The highlighted cells show the current piece, and the status text at the bottom identifies its position.
4. Use **NEXT** and **PREV** to move through the steps. Row and column numbers start at 1, and each position refers to the piece's top-left corner.

You can also drag a phone screenshot into the window to fill in the board and pieces. On macOS, **IMPORT** opens a file picker. The screenshot and detected regions appear on the right. Check the detected cells and correct them by clicking the grids if needed. Detection relies on the game's layout and colors, so it may be inaccurate with a different screenshot layout.

| Key | Action |
| --- | --- |
| `Space` | Solve the current board, like **SOLVE** |
| `N` / `B` | Show the next / previous step |
| `I` | Import an image; the native file picker currently works on macOS only |
| `R` | Clear the board and all three pieces |
| `S` | Clear completed rows and columns |

If no placement sequence works, the status text displays `No valid placement order found.` Check the board and piece inputs before trying again.

## Project files

- `main.py`: Pygame interface, controls, and step previews.
- `solver.py`: Placement search and row/column clearing.
- `screenshot_detector.py`: Board and piece detection from screenshots.
- `.github/workflows/static.yml`: Pygbag build and GitHub Pages deployment on pushes to `main`.
