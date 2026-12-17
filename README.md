# LinguaFlow Web 2.5.10 — natural neural speech

## Upgrade existing Render/GitHub deployment

Extract the ZIP and upload ALL files inside, replacing older files in the root
of screamsoda/linguaflow. The new neural_speech.py and updated server.py, server_models.py,
speech-playback.js, index.html, sw.js, requirements.txt and other files are required.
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
The build retains 2.5.9's translation checks, basic speech checks and
romanization checks. Then it downloads the five pinned neural voice packages
(roughly 470 MB total) and checks real non-silent WAV synthesis for each.
These downloads are **on Render**, not your PC or phone. No keys are required.
Each voice has its own test and status; an optional neural voice failure is
logged as a warning and will not break the working translation deployment.
Check Render build logs for PASS neural speech for mr, as, bn, bg and tl,
or WARNING for a failure. Build time may be longer. Do not upload model
weight files to GitHub.

Once live, verify https://linguaflow-nx3y.onrender.com/api/health returns
version 2.5.10, then hard-refresh https://screamsoda.github.io/linguaflow/
(Ctrl+Shift+R). Settings → Translation settings → Online only requires no
browser language packs or API keys. Under Speech playback, keep Voice
preference at Natural / automatic. Make sure Require on-device speech and
local playback voices is unchecked. Click Check natural voice status;
the five models should each show Ready if the build succeeded. Select each
language and click Listen to sample; the button toggles stop. The app displays
the voice engine in use. Try translating a fresh sentence and Listen or
Translate & Speak. No extra Build Command or environment variable is needed.

If a browser reports Unknown endpoint, the updated client checks the Render
version and tries /api/tts as an alternate endpoint only on the current
backend. Both endpoints return actual waveform bytes and the engine name.
Deploy the new server and web files together. If an old cached page remains,
refresh after GitHub Pages and Render both finish. The speech capability
endpoint is https://linguaflow-nx3y.onrender.com/api/speech (GET).

## Changes

- Neural MMS voices for Assamese, Bengali and Marathi (native-script
  tokenization), and Piper for Bulgarian and Tagalog. In Natural / automatic
  mode the five use these server voices even if a basic local voice exists;
  other languages retain matching browser-voice-first playback. Natural
  voice failures are explicit, not silently replaced with robotic eSpeak.
  System voice only and Basic server voice are opt-in alternatives.
- Tagalog uses an experimental Filipino audiobook voice based on Indonesian
  phonemization, so some pronunciation, especially mixed Tagalog/English,
  may be imperfect. MMS is trained on particular speech corpora and quality
  varies. Native-speaker listening tests are still needed.
- Natural voices run in isolated CPU processes one at a time; idle translation
  models are released before neural synthesis, and short repeat audio is
  cached in a bounded in-memory cache. Long passages play in small chunks.
  This protects memory but can require reloading translation models; Render's
  free 512 MB RAM/limited CPU can still be too small or slow. If logs show
  exit -9, memory exhaustion, or timeouts, use a matching system voice or
  a larger server, rather than assuming natural speech is working.
- Shared Listen/Stop, pause/resume and speed controls are retained. Neural
  audio gets the requested playback speed in the browser with pitch preservation.
  Offline or strict local speech mode never contacts the speech server.
  Online speech sends text to your Render service, not to a hosted TTS API.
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
Neither eSpeak nor neural synthesis adds Assamese speech recognition. The voice
audit shows separate verified neural and basic voice availability.
Cold starts, downloads and limited free CPU may still take many seconds.
A faster host or local server is required for reliably low latency.

## Tests

Local regression checks use mocked external/native model dependencies:
    python -m unittest discover -s tests -v
    node tests/test_client.cjs
    node tests/test_speech.cjs

Deployment smoke checks perform real translation inference and basic and
neural WAV synthesis. The new weights/native speech engines were not accessible
in the development environment. 21 Python unit/HTTP tests, both JavaScript
regression suites, and inline script syntax checks passed. Actual Render
CPU/memory, pronunciation, audio playback and translation semantics are pending
deployment/device verification. A script check alone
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

### New voice source and license notices (personal/noncommercial use)

- Meta MMS-TTS, ONNX exports by naklitechie: Assamese (asm), Bengali (ben),
  Marathi (mar). CC BY-NC 4.0; upstream models and attribution:
  https://huggingface.co/facebook/mms-tts-asm
  https://huggingface.co/facebook/mms-tts-ben
  https://huggingface.co/facebook/mms-tts-mar
  https://huggingface.co/naklitechie/mms-tts-as-ONNX
  https://huggingface.co/naklitechie/mms-tts-bn-ONNX
  https://huggingface.co/naklitechie/mms-tts-mr-ONNX
- Piper Bulgarian Dimitar: https://huggingface.co/rhasspy/piper-voices/tree/main/bg/bg_BG/dimitar/medium
  Model card identifies CC0 dataset. Piper runtime GPL-3.0-or-later.
- Ihor Shevchuk Filipino voice: https://huggingface.co/IhorShevchuk/piper-voice-tl-filipino
  CC BY-NC-SA 4.0; audiobook data Ridhesh Bhati, filipino-tts-10k (CC BY 4.0),
  base Indonesian news_tts medium. Experimental Tagalog phonemization.
- Runtime: https://github.com/OHF-Voice/piper1-gpl and
  https://github.com/microsoft/onnxruntime. Model cards are downloaded
  together with the models; the source ZIP contains no third-party weights.
  The noncommercial models are appropriate for personal learning; review
  their licenses before any commercial use.
