# Chess Lab

A local chess analysis app inspired by the workflow of Next Chess Move, with an original design and your two independent engines. No account, subscription, internet connection, or Python installation is needed for the packaged Windows app.

## Open the app

Extract **ChessLab-Windows-x64.zip**, keep the entire `ChessLab` folder together, and double-click **ChessLab.exe**. It opens in your normal web browser at `http://127.0.0.1:8765/`. In this workspace you can double-click `LaunchChessLab.cmd` instead. Reopening the launcher returns to the running app. If another service occupies port 8765, an available port is chosen; saved positions are specific to the browser and port.

Click **Close app** in the page footer when finished to stop its local server and engine. Closing only the browser tab leaves the app running, so you can reopen it without restarting the engine.

Use the launcher or `http://127.0.0.1:8765/`, rather than opening `webapp/static/index.html` directly. The source HTML now redirects to that local address; the app must be running first.

## Analyze and explore

**Move either side** is the default. Click a piece and its destination, or drag it, to freely rearrange the position. You can move Black ten times in a row, then White, without alternating turns or following movement rules. Select **Side to move** before calculating. **Undo edit** reverses a position change (up to 100 edits in the current session). Free edits create a new position; PGN export begins from that position. **Play moves** keeps normal chess rules, alternating turns, and game history. Both modes offer a promotion chooser for pawns reaching the last rank.

To start halfway through a game, paste a **FEN** into **Jump to any position / FEN** and click **Load**. Or use **PGN** to import a game and its history arrows to choose a particular move. **Set up position** offers a piece palette and **Clear board** to build a position directly.

Choose **SacrificeMonster** or **Engine1700**, set calculation time, and click **Calculate next move**. Only legal final positions can be analyzed; you can keep editing an incomplete position until it is ready. The arrow, suggested move, principal variation, depth, nodes, and evaluation update during the search. **Play [move]** applies the completed suggestion. **Stop calculation** returns the best move found so far.

The score is always from White's perspective: `+1.00` favors White; `−1.00` favors Black; `#2` means White can force mate in two, and `−#2` means Black can. The outcome bar uses Stockfish's estimated self-play outcomes, not a guarantee against a human. Engine1700 can choose a weaker move than the native analysis line; in that case its score is deliberately left blank. Material-investment labels describe projected principal variations, not proof of a sacrifice already played in a game.

**Flip** changes orientation. The four arrow buttons and move-history buttons explore earlier positions. Playing a new move there starts a new branch. **Reset** returns to the starting position. Use **Load** to import FEN, or **PGN** to paste a game or copy the current game. The three example positions demonstrate queen sacrifices, rook combinations, and positional exchange ideas.

The **piece palette is always visible**, including in Play moves and Move either side. Select a palette piece and click multiple squares to add copies, or drag a piece from the palette onto the board. Selecting a palette piece or Erase automatically enters position setup. Use **Move** to relocate pieces, **Erase** to remove them, and **Undo edit** to reverse a change. **Clear board** begins an empty setup. Set side to move and castling rights under Position details. Calculation becomes available when the position is legal. En passant and move counters can be edited in FEN; changing pieces or side clears the en passant target.

For Android, install **ChessLab.apk** from the same GitHub release. It runs on its own, without Termux.

When a newer version is published, a banner at the top of the page links to it. Download the new zip, close Chess Lab (Close app at the bottom of the page), and replace your ChessLab folder. Saved positions live in your browser and are kept.

**Save** stores the current position and history in this browser's local storage. **Saved positions** restores it. Preferences and the current board also survive reloads. Clearing browser site data removes these records. Nothing is uploaded. All page assets, piece artwork, and native engine calculation are local.

Keyboard: Tab navigates controls; arrow keys navigate board squares; Enter or Space selects a square. Enter while focus is outside controls starts calculation. Escape clears a selected square or closes a dialog.

## Performance and engine independence

The GUI sends UCI commands to the actual **Engine1700.exe** and **SacrificeMonster.exe** processes. The engine policies are unchanged. The GUI's search-time limit applies to native calculation; first use can take a few additional seconds to start the engine, allocate hash, and load the neural network. **Engine settings** changes Threads and Hash; automatic defaults adapt to the detected host. Engine1700 uses one thread and 128 MB by default. SacrificeMonster uses available logical CPU threads and a conservative fraction of RAM. Official Stockfish 19 selects its supported instruction implementation at runtime.

The same folder contains both independent console UCI engines for another chess GUI. Add `Engine1700.exe` or `SacrificeMonster.exe`; keep `_internal` and `core` beside them. The original two standalone engine distributions remain available separately.

## Source, rebuild, and tests

From the source workspace, run `Install.ps1`, then `Build.ps1` to build the independent engines, then `BuildGUI.ps1` to package the GUI. Source mode: `.venv\Scripts\python.exe ChessLab.py --open`. Options: `--port 8765`, `--no-browser`; `--port 0` uses a fresh port.

Run `.venv\Scripts\python.exe -m unittest tests.test_webapp -v` for real HTTP / UCI integration tests. `reports/gui-verification.json` documents manual browser and frozen-app checks. Original engine strength evidence and its sample-size limitations remain in `TEST_RESULTS.md`.

This app only listens on 127.0.0.1. JSON mutations require a per-session token and reject foreign origins. It is a single-user local application, not an internet hosting server. Do not expose it publicly. GNU GPL v3 applies; corresponding app, Stockfish, and chess source plus the exact neural-network file are included under `source`, with third-party notices under `licenses`.
