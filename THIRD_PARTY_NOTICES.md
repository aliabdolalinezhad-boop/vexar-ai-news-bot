# Third-party notices — VEXAR AI NEWS BOT

The application code in this repository is licensed under the MIT License
(see `LICENSE`). The app also uses and bundles third-party parts. Each part
keeps its own license:

| Part | Use | License |
| --- | --- | --- |
| Python | Runtime | PSF License |
| PyTorch | Local AI models | BSD-3-Clause |
| Hugging Face Transformers | Local AI models | Apache-2.0 |
| sentencepiece | Translation tokenizer | Apache-2.0 |
| python-telegram-bot | Telegram publishing | LGPL-3.0 |
| pywebview | Desktop window | BSD-3-Clause |
| Microsoft Edge WebView2 Runtime | Web view engine (installed by Windows) | Microsoft software license terms |
| Inno Setup | Windows installer | Inno Setup License |
| Hugging Face Hub | Model downloads | Apache-2.0 |

Local AI model files are not included in this repository. They are downloaded
from Hugging Face when the user selects local mode. Model names and licenses
are listed in `vexar/model_catalog.py`.

Online mode sends text to the AI provider that the user picks (for example
OpenRouter, Groq, or Google Gemini). That provider's own terms and privacy
rules apply.

For bug reports: aliabdolalinezhad@gmail.com
