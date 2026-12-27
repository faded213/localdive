# 第三方依赖 / Third-party dependencies

This repository distributes source code and dependency declarations only. It does not include the third-party Python packages, wheels, Qt binaries, model weights, tokenizers, proprietary assets, fonts, or screenshots. Each dependency retains its own license and notices. The MIT license in this repository applies only to the project's own source and documentation.

| Component | Upstream licensing and source |
|---|---|
| HTTPX | BSD-3-Clause. [Upstream metadata](https://github.com/encode/httpx/blob/master/pyproject.toml) |
| Pillow | MIT-CMU and notices inherited from PIL and bundled components. [Upstream LICENSE](https://github.com/python-pillow/Pillow/blob/main/LICENSE) |
| PySide6 / Qt for Python / Shiboken | LGPLv3, GPLv3, or commercial terms depending on the distribution; other bundled components have their own notices. [Qt for Python](https://doc.qt.io/qtforpython-6/), [LGPL guidance](https://doc.qt.io/qtforpython-6/overviews/qtdoc-lgpl.html) |
| pywin32 | Multiple licensing terms; consult source and wheel license files. [Upstream](https://github.com/mhammond/pywin32#licenses) |
| NumPy (optional voice) | BSD-3-Clause plus bundled component notices. [Upstream notice](https://github.com/numpy/numpy/blob/main/doc/source/license.rst) |
| sounddevice (optional voice) | MIT; underlying audio libraries have their own notices. [Upstream LICENSE](https://github.com/spatialaudio/python-sounddevice/blob/master/LICENSE) |
| sherpa-onnx (optional voice) | Apache-2.0 for upstream source with additional third-party notices where applicable. [Upstream LICENSE](https://github.com/k2-fsa/sherpa-onnx/blob/master/LICENSE) |

Dependency installs are under upstream licenses; if you redistribute wheels, binaries, Qt libraries or a packaged application, review the exact version's notices and redistribution obligations, including LGPL requirements, separately. The dependency list here is not a license for those packages.

SenseVoice, Silero VAD, visual-language-model weights and vocabulary files are obtained separately by the user. Their redistribution rights are not implied by the inference library license. This repository does not include or re-license them.

The project is an independent experimental assistant and does not claim affiliation with the listed third-party projects or providers.
