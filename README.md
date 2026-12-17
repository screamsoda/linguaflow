# LinguaFlow Web 2.5.9 — speech, script and translation reliability

## Upgrade existing Render/GitHub deployment

Extract the ZIP and upload ALL files inside, replacing older files in the root
of screamsoda/linguaflow. The new files speech-playback.js, speech_synth.py,
romanize_server.py, app-languages.json and updated requirements.txt are required.
Keep the existing Render configuration:

- PYTHON_VERSION=3.12.11
- LF_ALLOWED_ORIGINS=https://screamsoda.github.io
- Build Command:
  python -m pip install -r requirements.txt && python server_models.py --bootstrap && python -m py_compile server.py
- Start Command: python server.py
- Health Check Path: /api/health

Render prepares models ON THE SERVER, not in your browser. This build
pre-provisions 14 physical directions, including Spanish, Hindi, Marathi,
Assamese, Bulgarian, Bengali and Simplified Chinese, in both directions.
Traditional Chinese uses the same Chinese model with OpenCC script
conversion. Build logs test both Chinese forms and other preinstalled pairs.
The build also checks all 79 voice identifiers, synthesizes actual WAV
audio for Marathi, Assamese, Bengali, Bulgarian and both Chinese choices,
and checks Chinese and Indic romanization. A failed smoke check stops
deployment rather than falsely declaring a working engine. The existing
live deployment remains if Render rejects the build. Allow several minutes
or longer for model installation and testing.

Once live, verify https://linguaflow-nx3y.onrender.com/api/health returns
version 2.5.9, then hard-refresh https://screamsoda.github.io/linguaflow/
(Ctrl+Shift+R). Settings → Translation settings → Online only requires no
browser language packs or API keys. Test connection, then optionally run
Test online translation. The expanded test switches among multiple models
and may take time. Check all language capabilities shows the status of every
language, including the actual server's available voice list. It is a
capability audit, not proof of translation quality for every language.

## Changes

- Shared browser speech player checks for a matching installed voice,
  rather than using an arbitrary default-language voice. It detects browser
  errors and suspiciously immediate completion, then requests WAV
  synthesized with eSpeak NG on the independent server. Server voices
  sound robotic compared with neural/system voices; not all languages have
  a matching voice. No external TTS service/API key is needed. Online
  text is sent to Render for synthesis; offline/strict local mode never
  calls the server speech endpoint.
- Main Listen toggles start/stop; Stop playback cancels the active
  utterance/audio and outstanding voice requests. Shared speaker works
  with lessons, conversations, live captions, scan reading, etc. Scan
  pause/resume genuinely pauses/resumes the active local or server WAV.
- Pinyin with tones using pypinyin for both Chinese forms. Server includes
  romanization with translation responses and offers /api/romanize for
  source text or preexisting lessons. Bengali/Assamese get approximate
  spelling romanization, Hindi/Marathi retain Devanagari mapping, Japanese
  uses approximate Hepburn-style pykakasi, other scripts use broad AnyAscii
  approximate spelling. Not a native pronunciation guarantee (Arabic short
  vowels, Indic inherent vowels, contextual readings may be imperfect).
  English and Latin-only text do not receive repetitive romanization.
- Traditional Chinese converted from/to Simplified Chinese using OpenCC,
  rather than separate poor-quality zt model. A bounded length and loop
  detector rejects pathological generations and retries with constrained
  beam search. Script conversion is not Taiwan-localized terminology.
- Compact 17.7 MB int8 Paar models for English → Assamese, Hindi and
  Bengali replace bigger forward models by default to reduce model startup
  and CPU work. Public repositories pinned to commits, only CT2 data and
  license files, no remote code or token. Assamese → English uses
  Helsinki-NLP multilingual OPUS-MT; quality may be limited. If a compact
  model causes deployment or quality issues, set LF_FAST_INDIC=0 in
  Render and redeploy to use the original Argos/OPUS-MT models. The
  multilingual Assamese forward backup then uses >>asm<< and has low
  accuracy. Other previously tested language models remain unchanged.
- Faster short-text inference via bounded generation, larger per-request
  text limit to reduce round trips, built-in int8 CPU packed GEMM default
  and pre-provisioning. If Render reports excessive memory, set
  CT2_PACKED_GEMM=0 and redeploy. Total/server processing time appears
  in the main translation. Try two different sentences consecutively in
  the same direction (not a cached sentence). Free CPU may remain slow.

## Coverage and limitations

All 79 UI languages are audited against the model catalog. Independent
translation available for 49 selections including English and both
Chinese scripts. 30 selections, including Khmer, still depend on Google/
MyMemory external fallbacks, which may not accept requests from Render.
The capability check reports installed models, models to prepare on first
use and external-fallback-only routes, in each direction. Pivoting via
English can lower quality. One active model is retained in memory; disk
use is bounded at 4 GiB. Speech recognition still depends on the browser;
eSpeak is synthesis only and does not add Assamese recognition. The voice
audit shows actual available identifiers; missing voices cannot be promised.
Cold starts, downloads and limited free CPU may still take many seconds.
A faster host or local server is required for reliably low latency.

## Tests

Local regression checks use mocked external/native model dependencies:
    python -m unittest discover -s tests -v
    node tests/test_client.cjs
    node tests/test_speech.cjs

Deployment smoke checks perform real neural model inference and WAV
synthesis. These were not run here because the development environment
cannot access native model dependencies or remote weights. Local regression
and syntax checks passed; actual Render CPU/memory, audio and translation
semantics are pending deployment/device verification. A script check alone
does not establish correct translation.

For optional Windows local operation (not needed for Render), run
START_WINDOWS.bat with Python installed. To use independent local engines
instead of Render, install dependencies and bootstrap with Python 3.12
in the extracted folder. Unlike online mode, this downloads model files
onto your computer. Browser OCR and other learning features remain.

## Sources and licenses

- Helsinki-NLP OPUS-MT: https://huggingface.co/Helsinki-NLP/opus-mt-inc-en
  https://huggingface.co/Helsinki-NLP/opus-mt-en-inc
  https://huggingface.co/Helsinki-NLP/opus-mt-en-mr
  https://huggingface.co/Helsinki-NLP/opus-mt-mr-en
- Udgam Labs Paar (Apache-2.0):
  https://huggingface.co/udgamlabs/Paar-en-as
  https://huggingface.co/udgamlabs/Paar-en-hi
  https://huggingface.co/udgamlabs/Paar-en-bn
  Trained using IndicTrans2 generated targets (Gala et al., 2023,
  arXiv:2305.16307); model LICENSE and NOTICE are downloaded.
- Argos: https://github.com/argosopentech/argos-translate
- eSpeak NG: https://github.com/espeak-ng/espeak-ng (GPL-3.0);
  espeakng-loader installs native shared library and voice data on Render.
- OpenCC: https://pypi.org/project/opencc-python-reimplemented/
- pypinyin: https://pypi.org/project/pypinyin/
- AnyAscii: https://pypi.org/project/anyascii/
- pykakasi: https://pypi.org/project/pykakasi/
