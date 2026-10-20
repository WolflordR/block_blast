# pygbag: refresh
import asyncio
from pathlib import Path
import platform
import sys

import pygame

import screenshot_detector
import solver

pygame.init()

WHITE = (255, 255, 255)
GRAY = (200, 200, 200)
RED = (255, 50, 50)
LRED = (255, 100, 0)
LGRAY = (225, 225, 225)
FORUMGOLD = (255, 227, 132)
BANANA = (227, 207, 87)
BLACK = (0, 0, 0)
BLUE = (0, 0, 255)
GREEN = (0, 180, 0)

WIDTH = 50
HEIGHT = 50
MARGIN = 5
BIGM = 20
ROWS = 8
COLS = 8
PREVIEW_MAX_SIZE = (360, 640)

font = pygame.font.SysFont("Arial", 20, bold=True)
small_font = pygame.font.SysFont("Arial", 16)
WINDOW_SIZE = [1320, 1000]


def new_grid():
    return [[0] * COLS for _ in range(ROWS)]


def new_samples():
    return [[[0] * 5 for _ in range(5)] for _ in range(3)]


def clone_grid(grid):
    return [row[:] for row in grid]


def normalize_grid(grid):
    normalized = [[1 if cell else 0 for cell in row] for row in grid]
    solver.del_if_line(normalized)
    return normalized


def build_solution_plan(grid, sample_data):
    base_grid = normalize_grid(grid)
    result = solver.sol(clone_grid(base_grid), sample_data)
    return base_grid, result


def build_step_preview(base_grid, solution_plan, step_index):
    state = clone_grid(base_grid)

    if not solution_plan:
        return state

    applied_steps = min(step_index, len(solution_plan))
    for index in range(applied_steps):
        piece_index, row, col, shape = solution_plan[index]
        for drow, dcol in shape:
            state[row + drow][col + dcol] = 1
        solver.del_if_line(state)

    if step_index >= len(solution_plan):
        return state

    preview = clone_grid(state)
    piece_index, row, col, shape = solution_plan[step_index]
    preview_value = piece_index + 2
    for drow, dcol in shape:
        preview[row + drow][col + dcol] = preview_value
    return preview


def step_message(solution_plan, step_index):
    if not solution_plan:
        return "No valid placement order found."

    if step_index >= len(solution_plan):
        return f"Finished all {len(solution_plan)} steps. Press PREV or B to review."

    piece_index, row, col, _shape = solution_plan[step_index]
    return (
        f"Step {step_index + 1}/{len(solution_plan)}: place piece {piece_index + 1} "
        f"with its top-left at row {row + 1}, col {col + 1}."
    )


def choose_image_file():
    if sys.platform == "emscripten":
        return None, "Browser build does not support the native file picker. Drag an image into the page instead."

    system = platform.system()

    if system == "Darwin":
        import subprocess

        script = (
            'POSIX path of (choose file with prompt "Choose a Block Blast screenshot" '
            'of type {"public.image"})'
        )
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                check=False,
            )
        except Exception as exc:
            return None, f"Image picker failed to start: {exc}"

        if result.returncode != 0:
            stderr = result.stderr.strip()
            if stderr:
                if "User canceled" in stderr:
                    return None, "Import canceled."
                return None, f"Image picker failed: {stderr}"
            return None, "Import canceled."

        path = result.stdout.strip()
        if not path:
            return None, "Import canceled."
        return path, None

    return None, "Native picker unavailable here. Drag an image file into the window instead."


def import_image(path):
    detection = screenshot_detector.detect_from_file(path)
    preview_surface = fit_surface(detection.debug_surface, PREVIEW_MAX_SIZE)
    return detection, preview_surface, Path(path).name


def wrap_text(text, max_chars=48):
    words = text.split()
    if not words:
        return [""]

    lines = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if len(candidate) <= max_chars:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def fit_surface(surface, max_size):
    width, height = surface.get_size()
    scale = min(max_size[0] / width, max_size[1] / height, 1.0)
    new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
    return pygame.transform.smoothscale(surface, new_size)


def draw_button(screen, rect, label, is_hovered):
    color = BANANA if is_hovered else FORUMGOLD
    pygame.draw.rect(screen, color, rect)
    text_surface = font.render(label, True, BLACK)
    text_rect = text_surface.get_rect(center=rect.center)
    screen.blit(text_surface, text_rect)


async def main():
    screen = pygame.display.set_mode(WINDOW_SIZE)
    pygame.display.set_caption("Block Blast Solver")

    grid = new_grid()
    sample_data = new_samples()
    preview_surface = None
    imported_name = "No screenshot loaded"
    status_message = "Press I or click IMPORT to detect the board from a phone screenshot."
    solution_plan = None
    solution_base_grid = None
    current_step = 0

    clock = pygame.time.Clock()
    running = True

    while running:
        button_x = (MARGIN + WIDTH) * (COLS - 2) + MARGIN
        button_y = (MARGIN + WIDTH) * ROWS + MARGIN
        button_width = WIDTH * 2 + MARGIN
        solve_rect = pygame.Rect(button_x, button_y, button_width, HEIGHT)
        next_rect = pygame.Rect(button_x, button_y + (HEIGHT + MARGIN), button_width, HEIGHT)
        prev_rect = pygame.Rect(button_x, button_y + 2 * (HEIGHT + MARGIN), button_width, HEIGHT)
        import_rect = pygame.Rect(button_x, button_y + 3 * (HEIGHT + MARGIN), button_width, HEIGHT)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.DROPFILE:
                try:
                    detection, preview_surface, imported_name = import_image(event.file)
                    grid = detection.grid
                    sample_data = detection.samples
                    status_message = detection.message
                    solution_plan = None
                    solution_base_grid = None
                    current_step = 0
                except Exception as exc:
                    status_message = f"Import failed: {exc}"
            elif event.type == pygame.MOUSEBUTTONDOWN:
                pos = pygame.mouse.get_pos()
                column = pos[0] // (WIDTH + MARGIN)
                row = pos[1] // (HEIGHT + MARGIN)
                sx = (pos[0] - (WIDTH + MARGIN) * COLS - MARGIN - BIGM) // (WIDTH + MARGIN)
                sy = pos[1] // (HEIGHT + MARGIN)

                if 0 <= row < ROWS and 0 <= column < COLS:
                    grid[row][column] = 0 if grid[row][column] else 1
                    solution_plan = None
                    solution_base_grid = None
                    current_step = 0
                    status_message = "Board updated."
                elif solve_rect.collidepoint(pos):
                    solution_base_grid, solution_plan = build_solution_plan(grid, sample_data)
                    grid = clone_grid(solution_base_grid)
                    current_step = 0
                    status_message = step_message(solution_plan, current_step)
                elif next_rect.collidepoint(pos):
                    if solution_plan:
                        current_step = min(current_step + 1, len(solution_plan))
                        status_message = step_message(solution_plan, current_step)
                    else:
                        status_message = "Solve first to get step-by-step instructions."
                elif prev_rect.collidepoint(pos):
                    if solution_plan:
                        current_step = max(current_step - 1, 0)
                        status_message = step_message(solution_plan, current_step)
                    else:
                        status_message = "Solve first to get step-by-step instructions."
                elif import_rect.collidepoint(pos):
                    path, error = choose_image_file()
                    if error:
                        status_message = error
                    else:
                        try:
                            detection, preview_surface, imported_name = import_image(path)
                            grid = detection.grid
                            sample_data = detection.samples
                            status_message = detection.message
                            solution_plan = None
                            solution_base_grid = None
                            current_step = 0
                        except Exception as exc:
                            status_message = f"Import failed: {exc}"
                elif 1 <= sx <= 5:
                    s_col = sx - 1
                    target_s = -1
                    s_row = -1

                    if 0 <= sy <= 4:
                        target_s, s_row = 0, sy
                    elif 6 <= sy <= 10:
                        target_s, s_row = 1, sy - 6
                    elif 12 <= sy <= 16:
                        target_s, s_row = 2, sy - 12

                    if target_s != -1:
                        sample_data[target_s][s_row][s_col] = 1 - sample_data[target_s][s_row][s_col]
                        solution_plan = None
                        solution_base_grid = None
                        current_step = 0
                        status_message = "Piece pattern updated."
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_r:
                    grid = new_grid()
                    sample_data = new_samples()
                    preview_surface = None
                    imported_name = "No screenshot loaded"
                    status_message = "Board and pieces cleared."
                    solution_plan = None
                    solution_base_grid = None
                    current_step = 0
                elif event.key == pygame.K_s:
                    solver.del_if_line(grid)
                    status_message = "Completed rows and columns cleared."
                    solution_plan = None
                    solution_base_grid = None
                    current_step = 0
                elif event.key == pygame.K_SPACE:
                    solution_base_grid, solution_plan = build_solution_plan(grid, sample_data)
                    grid = clone_grid(solution_base_grid)
                    current_step = 0
                    status_message = step_message(solution_plan, current_step)
                elif event.key == pygame.K_n:
                    if solution_plan:
                        current_step = min(current_step + 1, len(solution_plan))
                        status_message = step_message(solution_plan, current_step)
                    else:
                        status_message = "Solve first to get step-by-step instructions."
                elif event.key == pygame.K_b:
                    if solution_plan:
                        current_step = max(current_step - 1, 0)
                        status_message = step_message(solution_plan, current_step)
                    else:
                        status_message = "Solve first to get step-by-step instructions."
                elif event.key == pygame.K_i:
                    path, error = choose_image_file()
                    if error:
                        status_message = error
                    else:
                        try:
                            detection, preview_surface, imported_name = import_image(path)
                            grid = detection.grid
                            sample_data = detection.samples
                            status_message = detection.message
                            solution_plan = None
                            solution_base_grid = None
                            current_step = 0
                        except Exception as exc:
                            status_message = f"Import failed: {exc}"

        screen.fill(WHITE)
        display_grid = (
            build_step_preview(solution_base_grid, solution_plan, current_step)
            if solution_base_grid is not None
            else grid
        )

        for row in range(ROWS):
            for column in range(COLS):
                mouse_pos = pygame.mouse.get_pos()
                hover_col = mouse_pos[0] // (WIDTH + MARGIN)
                hover_row = mouse_pos[1] // (HEIGHT + MARGIN)
                if display_grid[row][column] == 1:
                    color = RED if (row != hover_row or column != hover_col) else LRED
                elif display_grid[row][column] == 2:
                    color = BLUE
                elif display_grid[row][column] == 3:
                    color = BLACK
                elif display_grid[row][column] == 4:
                    color = GREEN
                elif row == hover_row and column == hover_col:
                    color = LGRAY
                else:
                    color = GRAY

                rect_x = (MARGIN + WIDTH) * column + MARGIN
                rect_y = (MARGIN + HEIGHT) * row + MARGIN
                pygame.draw.rect(screen, color, [rect_x, rect_y, WIDTH, HEIGHT])

        mouse_pos = pygame.mouse.get_pos()

        draw_button(screen, solve_rect, "SOLVE", solve_rect.collidepoint(mouse_pos))
        draw_button(screen, next_rect, "NEXT", next_rect.collidepoint(mouse_pos))
        draw_button(screen, prev_rect, "PREV", prev_rect.collidepoint(mouse_pos))
        draw_button(screen, import_rect, "IMPORT", import_rect.collidepoint(mouse_pos))

        mpos = pygame.mouse.get_pos()
        msx = (mpos[0] - (WIDTH + MARGIN) * COLS - MARGIN - BIGM) // (WIDTH + MARGIN)
        msy = mpos[1] // (HEIGHT + MARGIN)

        for block_index in range(3):
            for col in range(1, 6):
                for row in range(1, 6):
                    if block_index == 0:
                        visual_y_offset = row - 1
                        check_y = row - 1
                    elif block_index == 1:
                        visual_y_offset = row + 5
                        check_y = row + 5
                    else:
                        visual_y_offset = row + 11
                        check_y = row + 11

                    srect_x = (MARGIN + WIDTH) * (COLS + col) + MARGIN + BIGM
                    srect_y = (MARGIN + WIDTH) * visual_y_offset + MARGIN
                    s_rect = pygame.Rect(srect_x, srect_y, WIDTH, HEIGHT)

                    is_on = sample_data[block_index][row - 1][col - 1] == 1
                    is_hover = msx == col and msy == check_y
                    if is_on:
                        scolor = LRED if is_hover else RED
                    else:
                        scolor = LGRAY if is_hover else GRAY
                    pygame.draw.rect(screen, scolor, s_rect)

        preview_title = font.render("Screenshot Preview", True, BLACK)
        screen.blit(preview_title, (900, 15))
        name_surface = small_font.render(imported_name, True, BLACK)
        screen.blit(name_surface, (900, 45))
        preview_box = pygame.Rect(900, 75, PREVIEW_MAX_SIZE[0], PREVIEW_MAX_SIZE[1])
        pygame.draw.rect(screen, LGRAY, preview_box, 2)
        if preview_surface is not None:
            screen.blit(preview_surface, preview_box.topleft)

        help_lines = [
            "R: clear board and pieces",
            "S: clear completed rows/cols",
            "SPACE: solve current state",
            "N: show next step",
            "B: show previous step",
            "I: import a phone screenshot",
            "You can also drag a screenshot file into this window.",
            "SOLVE now gives step-by-step instructions instead of drawing all moves at once.",
        ]
        for index, line in enumerate(help_lines):
            screen.blit(small_font.render(line, True, BLACK), (900, 740 + index * 24))

        for index, line in enumerate(wrap_text(status_message)):
            screen.blit(small_font.render(line, True, BLACK), (20, 955 - (len(wrap_text(status_message)) - index - 1) * 20))

        pygame.display.flip()
        await asyncio.sleep(0)
        clock.tick(60)

    pygame.quit()


if __name__ == "__main__":
    asyncio.run(main())
