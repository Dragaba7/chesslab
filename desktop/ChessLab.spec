# PyInstaller recipe for the desktop app: ChessLab.exe (the board, no console window)
# plus the two console UCI engines, all sharing one _internal folder.
# Build from the repository root:  pyinstaller desktop/ChessLab.spec
# Then put Stockfish at dist/ChessLab/core/stockfish(.exe).
import os

root = os.path.abspath(".")
datas = [(os.path.join(root, "webapp", "static"), "webapp/static")]
if os.path.exists(os.path.join(root, "webapp", "build.json")):
    datas.append((os.path.join(root, "webapp", "build.json"), "webapp"))
icon = os.path.join(root, "desktop", "chesslab.ico")
icon = icon if os.path.exists(icon) else None


def program(script):
    return Analysis([os.path.join(root, script)], pathex=[root], datas=datas if script == "ChessLab.py" else [],
                    hiddenimports=["chess.pgn", "chess.engine"], excludes=["tkinter"])


def executable(analysis, name, console):
    return EXE(PYZ(analysis.pure), analysis.scripts, [], exclude_binaries=True, name=name,
               console=console, icon=icon, upx=False)


gui, sixteen, monster = program("ChessLab.py"), program("Engine1700.py"), program("SacrificeMonster.py")
gui_exe = executable(gui, "ChessLab", console=False)
sixteen_exe = executable(sixteen, "Engine1700", console=True)
monster_exe = executable(monster, "SacrificeMonster", console=True)

coll = COLLECT(gui_exe, gui.binaries, gui.datas,
               sixteen_exe, sixteen.binaries, sixteen.datas,
               monster_exe, monster.binaries, monster.datas,
               name="ChessLab", upx=False)
