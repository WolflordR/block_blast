from collections import deque
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pygame


BOARD_NORM_RECT = (0.05, 0.22, 0.95, 0.66)
BOARD_SEARCH_RECT = (0.02, 0.16, 0.98, 0.70)
TRAY_NORM_RECT = (0.05, 0.70, 0.95, 0.94)


@dataclass
class DetectionResult:
    grid: list[list[int]]
    samples: list[list[list[int]]]
    debug_surface: pygame.Surface
    message: str


def detect_from_file(path):
    surface = pygame.image.load(path)
    return detect_from_surface(surface, Path(path).name)


def detect_from_surface(surface, label="image"):
    rgb = _surface_to_rgb_array(surface)
    width = rgb.shape[1]
    height = rgb.shape[0]

    board_rect = _detect_board_rect(rgb, width, height)
    tray_rect = _normalized_rect_to_pixels(TRAY_NORM_RECT, width, height)

    grid = _detect_board(rgb, board_rect)
    samples, sample_boxes = _detect_samples(rgb, tray_rect)
    debug_surface = _build_debug_surface(surface, board_rect, tray_rect, sample_boxes)

    occupied = sum(sum(row) for row in grid)
    piece_sizes = [sum(sum(row) for row in sample) for sample in samples]
    message = (
        f"Imported {label}: {occupied} filled cells, "
        f"pieces {piece_sizes[0]}/{piece_sizes[1]}/{piece_sizes[2]}"
    )
    return DetectionResult(grid=grid, samples=samples, debug_surface=debug_surface, message=message)


def _surface_to_rgb_array(surface):
    array = pygame.surfarray.array3d(surface)
    return np.transpose(array, (1, 0, 2)).astype(np.float32)


def _normalized_rect_to_pixels(norm_rect, width, height):
    left = max(0, min(width - 1, int(width * norm_rect[0])))
    top = max(0, min(height - 1, int(height * norm_rect[1])))
    right = max(left + 1, min(width, int(width * norm_rect[2])))
    bottom = max(top + 1, min(height, int(height * norm_rect[3])))
    return (left, top, right, bottom)


def _crop(rgb, rect):
    left, top, right, bottom = rect
    return rgb[top:bottom, left:right]


def _detect_board_rect(rgb, width, height):
    fallback = _normalized_rect_to_pixels(BOARD_NORM_RECT, width, height)
    search_rect = _normalized_rect_to_pixels(BOARD_SEARCH_RECT, width, height)
    region = _crop(rgb, search_rect)
    brightness = region.mean(axis=2)
    threshold = float(np.percentile(brightness, 18))
    dark_mask = brightness <= threshold
    boxes = _find_connected_component_boxes(dark_mask)

    best_box = None
    best_score = None
    for box in boxes:
        box_width = box[2] - box[0]
        box_height = box[3] - box[1]
        area = box_width * box_height
        if area < region.shape[0] * region.shape[1] * 0.08:
            continue

        aspect = box_width / max(1, box_height)
        if not 0.8 <= aspect <= 1.2:
            continue

        center_y = (box[1] + box[3]) / 2
        vertical_bias = abs(center_y - region.shape[0] * 0.48) / max(1.0, region.shape[0])
        score = -area + vertical_bias * 5000
        if best_score is None or score < best_score:
            best_score = score
            best_box = box

    if best_box is None:
        return fallback

    padding = 2
    left, top, right, bottom = best_box
    return (
        max(0, search_rect[0] + left - padding),
        max(0, search_rect[1] + top - padding),
        min(width, search_rect[0] + right + padding),
        min(height, search_rect[1] + bottom + padding),
    )


def _detect_board(rgb, board_rect):
    board = _crop(rgb, board_rect)
    height, width = board.shape[:2]
    means = np.zeros((8, 8, 3), dtype=np.float32)

    for row in range(8):
        for col in range(8):
            x0 = int((col + 0.22) * width / 8)
            x1 = int((col + 0.78) * width / 8)
            y0 = int((row + 0.22) * height / 8)
            y1 = int((row + 0.78) * height / 8)
            patch = board[y0:y1, x0:x1]
            means[row, col] = patch.mean(axis=(0, 1))

    saturation = means.max(axis=2) - means.min(axis=2)
    flat_sat = saturation.reshape(-1)
    sample_size = max(10, len(flat_sat) // 4)
    empty_indices = np.argsort(flat_sat)[:sample_size]

    flat_means = means.reshape(-1, 3)
    empty_ref = flat_means[empty_indices].mean(axis=0)
    distances = np.linalg.norm(means - empty_ref, axis=2)
    empty_distances = distances.reshape(-1)[empty_indices]
    empty_saturation = flat_sat[empty_indices]

    distance_threshold = max(
        22.0,
        float(empty_distances.mean() + empty_distances.std() * 3.5 + 8.0),
    )
    saturation_threshold = max(8.0, float(empty_saturation.mean() + 8.0))
    brightness_threshold = float(empty_ref.mean() + 40.0)

    grid = []
    for row in range(8):
        grid_row = []
        for col in range(8):
            occupied = (
                distances[row, col] > distance_threshold
                and (
                    saturation[row, col] > saturation_threshold
                    or means[row, col].mean() > brightness_threshold
                )
            )
            grid_row.append(1 if occupied else 0)
        grid.append(grid_row)
    return grid


def _detect_samples(rgb, tray_rect):
    tray = _crop(rgb, tray_rect)
    mask = _build_color_mask(tray)
    raw_boxes = _find_connected_component_boxes(mask)
    raw_boxes = _filter_piece_boxes(raw_boxes, tray.shape[1], tray.shape[0])
    grouped_boxes, slot_boxes = _group_boxes_by_piece(raw_boxes, tray.shape[1], tray.shape[0])

    samples = []
    absolute_boxes = []
    for index, box in enumerate(grouped_boxes[:3]):
        samples.append(_sample_from_box(mask, box, slot_boxes[index]))
        absolute_boxes.append(_offset_box(box, tray_rect[0], tray_rect[1]))

    while len(samples) < 3:
        samples.append([[0] * 5 for _ in range(5)])
        absolute_boxes.append((tray_rect[0], tray_rect[1], tray_rect[0] + 1, tray_rect[1] + 1))

    return samples, absolute_boxes


def _filter_piece_boxes(boxes, width, height):
    if not boxes:
        return boxes

    filtered = []
    top_limit = height * 0.58
    center_limit = height * 0.52

    for box in boxes:
        left, top, right, bottom = box
        center_y = (top + bottom) / 2
        box_height = bottom - top
        box_width = right - left

        if top > top_limit:
            continue
        if center_y > center_limit:
            continue
        if box_height < height * 0.08:
            continue
        if box_width < width * 0.025:
            continue
        filtered.append(box)

    return filtered if len(filtered) >= 3 else boxes


def _build_color_mask(region):
    flat = region.reshape(-1, 3)
    bg = np.median(flat, axis=0)
    distance = np.linalg.norm(region - bg, axis=2)
    saturation = region.max(axis=2) - region.min(axis=2)

    distance_cut = max(30.0, float(np.percentile(distance, 70) * 0.85))
    saturation_cut = max(14.0, float(np.percentile(saturation, 60) * 0.8))
    mask = (distance > distance_cut) & (saturation > saturation_cut)
    return _remove_lonely_pixels(mask)


def _remove_lonely_pixels(mask):
    height, width = mask.shape
    cleaned = mask.copy()
    for row in range(height):
        for col in range(width):
            if not mask[row, col]:
                continue
            neighbors = 0
            for drow in (-1, 0, 1):
                for dcol in (-1, 0, 1):
                    nrow = row + drow
                    ncol = col + dcol
                    if 0 <= nrow < height and 0 <= ncol < width and mask[nrow, ncol]:
                        neighbors += 1
            if neighbors <= 2:
                cleaned[row, col] = False
    return cleaned


def _find_connected_component_boxes(mask):
    height, width = mask.shape
    visited = np.zeros((height, width), dtype=bool)
    min_area = max(100, int(mask.size * 0.002))
    boxes = []

    for row in range(height):
        for col in range(width):
            if visited[row, col] or not mask[row, col]:
                continue

            queue = deque([(row, col)])
            visited[row, col] = True
            area = 0
            min_row = max_row = row
            min_col = max_col = col

            while queue:
                current_row, current_col = queue.popleft()
                area += 1
                min_row = min(min_row, current_row)
                max_row = max(max_row, current_row)
                min_col = min(min_col, current_col)
                max_col = max(max_col, current_col)

                for drow, dcol in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    next_row = current_row + drow
                    next_col = current_col + dcol
                    if not (0 <= next_row < height and 0 <= next_col < width):
                        continue
                    if visited[next_row, next_col] or not mask[next_row, next_col]:
                        continue
                    visited[next_row, next_col] = True
                    queue.append((next_row, next_col))

            if area >= min_area:
                padding = 4
                boxes.append(
                    (
                        max(0, min_col - padding),
                        max(0, min_row - padding),
                        min(width, max_col + padding + 1),
                        min(height, max_row + padding + 1),
                    )
                )
    return boxes


def _split_fallback_boxes(mask):
    height, width = mask.shape
    boxes = []
    for index in range(3):
        left = int(index * width / 3)
        right = int((index + 1) * width / 3)
        region = mask[:, left:right]
        coords = np.argwhere(region)
        if coords.size == 0:
            boxes.append((left, 0, right, height))
            continue
        min_row, min_col = coords.min(axis=0)
        max_row, max_col = coords.max(axis=0)
        boxes.append(
            (
                max(0, left + int(min_col) - 4),
                max(0, int(min_row) - 4),
                min(width, left + int(max_col) + 5),
                min(height, int(max_row) + 5),
            )
        )
    return boxes


def _group_boxes_by_piece(boxes, width, height):
    grouped = [None, None, None]
    slot_boxes = [[], [], []]

    for box in boxes:
        center_x = (box[0] + box[2]) / 2
        index = min(2, max(0, int(center_x * 3 / max(1, width))))
        grouped[index] = _merge_boxes(grouped[index], box)
        slot_boxes[index].append(box)

    fallback = _split_fallback_boxes(np.zeros((height, width), dtype=bool))
    result = []
    for index in range(3):
        result.append(grouped[index] if grouped[index] is not None else fallback[index])
    return result, slot_boxes


def _merge_boxes(existing, new_box):
    if existing is None:
        return new_box

    return (
        min(existing[0], new_box[0]),
        min(existing[1], new_box[1]),
        max(existing[2], new_box[2]),
        max(existing[3], new_box[3]),
    )


def _sample_from_box(mask, box, slot_boxes=None):
    left, top, right, bottom = box
    region = mask[top:bottom, left:right]
    if not region.any():
        return [[0] * 5 for _ in range(5)]

    shape = _infer_shape_grid(region, slot_boxes or [], box)
    sample = [[0] * 5 for _ in range(5)]
    for row in range(min(5, len(shape))):
        for col in range(min(5, len(shape[0]))):
            sample[row][col] = shape[row][col]
    return _normalize_sample(sample)


def _infer_shape_grid(region, slot_boxes, merged_box):
    hinted_shape = _infer_shape_with_box_hints(region, slot_boxes, merged_box)
    if hinted_shape is not None:
        return hinted_shape

    height, width = region.shape
    region_float = region.astype(np.float32)
    best_score = None
    best_shape = [[0]]

    for rows in range(1, 6):
        for cols in range(1, 6):
            cell_h = height / rows
            cell_w = width / cols
            ratios = np.zeros((rows, cols), dtype=np.float32)

            for row in range(rows):
                for col in range(cols):
                    y0 = int(row * cell_h)
                    y1 = max(y0 + 1, int((row + 1) * cell_h))
                    x0 = int(col * cell_w)
                    x1 = max(x0 + 1, int((col + 1) * cell_w))
                    patch = region_float[y0:y1, x0:x1]
                    ratios[row, col] = float(patch.mean())

            occupancy = ratios >= 0.35
            if not occupancy.any():
                continue

            score = float(((1.0 - ratios[occupancy]) ** 2).sum() + (ratios[~occupancy] ** 2).sum())
            score += abs(cell_h - cell_w) / max(cell_h, cell_w)

            if not occupancy.any(axis=0).all():
                score += 1.2
            if not occupancy.any(axis=1).all():
                score += 1.2

            filled = int(occupancy.sum())
            score += abs(filled - region.sum() / max(1.0, min(cell_h, cell_w) ** 2)) * 0.15

            if best_score is None or score < best_score:
                best_score = score
                best_shape = occupancy.astype(int).tolist()

    return best_shape


def _infer_shape_with_box_hints(region, slot_boxes, merged_box):
    if len(slot_boxes) < 2:
        return None

    cols_hint = _count_clusters([(box[0] + box[2]) / 2 for box in slot_boxes])
    rows_hint = _count_clusters([(box[1] + box[3]) / 2 for box in slot_boxes])

    total_width = merged_box[2] - merged_box[0]
    total_height = merged_box[3] - merged_box[1]

    if cols_hint > 1 and rows_hint == 1:
        cell = total_width / cols_hint
        rows_hint = max(1, min(5, round(total_height / max(1.0, cell))))
    elif rows_hint > 1 and cols_hint == 1:
        cell = total_height / rows_hint
        cols_hint = max(1, min(5, round(total_width / max(1.0, cell))))

    if not (1 <= rows_hint <= 5 and 1 <= cols_hint <= 5):
        return None

    if abs((total_height / rows_hint) - (total_width / cols_hint)) > max(total_width, total_height) * 0.18:
        return None

    region_float = region.astype(np.float32)
    cell_h = region.shape[0] / rows_hint
    cell_w = region.shape[1] / cols_hint
    ratios = np.zeros((rows_hint, cols_hint), dtype=np.float32)

    for row in range(rows_hint):
        for col in range(cols_hint):
            y0 = int(row * cell_h)
            y1 = max(y0 + 1, int((row + 1) * cell_h))
            x0 = int(col * cell_w)
            x1 = max(x0 + 1, int((col + 1) * cell_w))
            ratios[row, col] = float(region_float[y0:y1, x0:x1].mean())

    occupancy = (ratios >= 0.3).astype(int).tolist()
    return occupancy


def _count_clusters(values):
    if not values:
        return 0

    values = sorted(values)
    diffs = [values[index + 1] - values[index] for index in range(len(values) - 1)]
    if not diffs:
        return 1

    gap_threshold = max(20.0, np.median(diffs) * 0.6)
    count = 1
    for diff in diffs:
        if diff > gap_threshold:
            count += 1
    return count
def _projection_bands(projection, opposite_dim):
    if opposite_dim <= 0:
        return []

    threshold = max(2.0, opposite_dim * 0.16)
    active = projection >= threshold
    bands = []
    start = None

    for index, is_active in enumerate(active):
        if is_active and start is None:
            start = index
        elif not is_active and start is not None:
            bands.append((start, index))
            start = None

    if start is not None:
        bands.append((start, len(active)))
    return bands


def _normalize_sample(sample):
    filled = [(row, col) for row in range(5) for col in range(5) if sample[row][col]]
    if not filled:
        return [[0] * 5 for _ in range(5)]

    min_row = min(row for row, _ in filled)
    min_col = min(col for _, col in filled)
    normalized = [[0] * 5 for _ in range(5)]
    for row, col in filled:
        normalized[row - min_row][col - min_col] = 1
    return normalized


def _offset_box(box, offset_x, offset_y):
    left, top, right, bottom = box
    return (left + offset_x, top + offset_y, right + offset_x, bottom + offset_y)


def _box_area(box):
    left, top, right, bottom = box
    return max(0, right - left) * max(0, bottom - top)


def _build_debug_surface(surface, board_rect, tray_rect, sample_boxes):
    debug = surface.copy()
    pygame.draw.rect(debug, (0, 255, 0), pygame.Rect(*_rect_to_xywh(board_rect)), 6)
    pygame.draw.rect(debug, (255, 215, 0), pygame.Rect(*_rect_to_xywh(tray_rect)), 4)

    colors = [(255, 90, 90), (90, 170, 255), (120, 220, 120)]
    for index, box in enumerate(sample_boxes[:3]):
        pygame.draw.rect(debug, colors[index], pygame.Rect(*_rect_to_xywh(box)), 5)
    return debug


def _rect_to_xywh(rect):
    left, top, right, bottom = rect
    return (left, top, right - left, bottom - top)
