# Third-party software and corresponding source

This project is distributed under GNU GPL version 3 or later; see LICENSE.

* **Stockfish 19**, official-stockfish contributors: GPLv3. Unmodified official stable universal Windows x86-64 binary, embedded NNUE network, and corresponding source. Release: https://github.com/official-stockfish/Stockfish/releases/tag/sf_19 . The downloaded asset's SHA256 and executable SHA256 are recorded in `vendor/manifest.json` and each portable folder's `core/manifest.json`. Each portable folder includes the exact Stockfish source archive, exported embedded NNUE network, license, and AUTHORS. No claim of authorship of Stockfish is made.
* **python-chess / chess 1.11.2**, Niklas Fiekas and contributors: GPLv3 or later. https://github.com/niklasf/python-chess . Python chess rules, legal move validation, test tooling, and the GUI's SVG chess-piece artwork generated with chess.svg. Source: https://pypi.org/project/chess/1.11.2/#files .
* **psutil 7.2.2**, Giampaolo Rodola and contributors: BSD 3-Clause. https://github.com/giampaolo/psutil . Hardware topology and memory defaults.
* **py-cpuinfo 9.0.0**, contributors: MIT. https://github.com/workhorsy/py-cpuinfo . Hardware report only; engines do not need this at runtime.
* **Python 3.14.8**, Python Software Foundation and contributors: PSF license and included third-party notices. Portable builds bundle the interpreter and its license.
* **PyInstaller 6.22.3**, contributors: GPL with bootloader exception permitting application distribution. https://pyinstaller.org/ . Build dependency; application remains GPLv3 or later.

Portable builds carry licenses under `licenses/`, corresponding project source under `source/chess-engines-source.zip`, python-chess's original source distribution under `source/chess-1.11.2.tar.gz`, Stockfish's source under `source/sf_19-source.zip`, and its exact net under `source/nn-1a298aa575a0.nnue`. For rebuilding the Stockfish core, extract its source, place that net in `src/`, and use the included Makefile, e.g. `make -j profile-build ARCH=x86-64-universal` in an appropriate MinGW/MSYS2 build environment. The official release binary is already optimized and automatically selects CPU instructions.

Source game scores in tests are factual, public-domain move sequences. Reference examples: [Morphy's Opera game](https://lichess.org/study/aVdQHxwx), [Petrosian's exchange sacrifice](https://exeterchessclub.org.uk/content/exchange-sacrifices), and [Shirov's bishop sacrifice](https://lichess.org/study/dRde5aVj/eOCbvbuF). No annotated prose or images from those sources are included.

The Chess Lab GUI has an original design, inspired by the general analysis workflow at Next Chess Move. It is independent of that service and uses no Next Chess Move code or artwork. The GUI package includes its corresponding project source as `source/chesslab-source.zip`.
