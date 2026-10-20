# Block Blast Solver

一個用 Pygame 製作的 Block Blast 輔助工具。可手動輸入 8×8 棋盤與三個方塊，也能從手機遊戲截圖嘗試辨識棋盤和方塊，接著逐步預覽放置順序。

## 本機執行

需要 Python 3.11 以上。於專案目錄執行：

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install pygame numpy
python main.py
```

Windows 的虛擬環境啟用指令是 `venv\Scripts\activate`。

## 使用方式

1. 點選左側 8×8 棋盤的格子，標示目前已被佔用的位置。
2. 點選中間三組 5×5 格子，輸入這一輪的三個方塊。每組方塊的格子可以再次點選取消。
3. 按 **SOLVE** 計算放置順序。棋盤上會用顏色標出目前步驟的方塊，底部文字會顯示方塊編號與放置位置。
4. 按 **NEXT**、**PREV** 查看後續或先前步驟。位置以左上角為基準，行與列從 1 開始計數。

也可以把手機截圖拖進視窗，讓程式嘗試填入棋盤與三個方塊。在 macOS 上可按 **IMPORT** 選擇圖片。右側會顯示截圖與辨識範圍；辨識結果請先核對，必要時直接點選格子修正。截圖辨識依賴遊戲畫面的相對位置及顏色，版面不同時可能不準確。

| 按鍵 | 功能 |
| --- | --- |
| `Space` | 計算解法，與 SOLVE 相同 |
| `N` / `B` | 下一步 / 上一步 |
| `I` | 匯入圖片；原生檔案選擇器目前僅支援 macOS |
| `R` | 清空棋盤與三個方塊 |
| `S` | 清除已填滿的行與列 |

若沒有可行的放置順序，底部會顯示 `No valid placement order found.`。請檢查棋盤與方塊輸入是否正確。

## 專案檔案

- `main.py`：Pygame 視窗、操作與步驟預覽。
- `solver.py`：搜尋三個方塊的可行放置順序，並處理行列消除。
- `screenshot_detector.py`：從截圖辨識棋盤與方塊。
- `.github/workflows/static.yml`：推送到 `main` 時，使用 Pygbag 建置並部署 GitHub Pages。
