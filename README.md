# LinguaFlow Web 2.5.12 — faster voice playback and expanded translation

## What's new in 2.5.12

- Natural voices and all prior translation models are unchanged. The first
  natural-voice segment is now prepared in the background after pressing
  Translate (toggle Settings → Speech playback → Prepare natural audio after
  translating). Listen reuses the same in-flight request or cached audio.
  This is enabled by default for the ten natural server voices, not strict
  offline/system voice mode. It uses server CPU even if you do not listen.
- During long neural playback, the next segment is requested while the
  current segment plays. Stop cancels pending browser requests. A server
  that already started inference may still finish it.
- Idle voice-worker retention is now 180 seconds (LF_VOICE_IDLE_SECONDS is
  adjustable from 30 to 300). Memory guards still evict it as needed.
- Arabic now uses curated Modern Standard Arabic words and phrases, written
  diacritics, shadda, sun-letter articles and a transparent spelling fallback.
  For unknown unvowelled forms, “some short vowels unwritten” means the
  output is a transliteration, not a guessed pronunciation. English and
  other Latin-only text still omit romanization. Arabic examples:
  صباح الخير → ṣabāḥ al-khayr; مَرْحَبًا → marḥaban.
- Important: the source-code changes were tested with mocked requests and
  synthetic audio. They do not establish first-utterance Render latency.
  A new short utterance from Translate & Speak still needs model inference;
  the free instance may remain slow. A larger CPU allocation or a local
  backend is the next step if warm synthesis remains slow. Do not downgrade
  the voice quality just to obtain a misleading speed improvement.
- Use all extracted files, including arabic_roman.py and arabic_data.json.
  No additional requirements or changes to the existing Build Command.

## Upgrade the existing GitHub / Render deployment

1. Extract this ZIP. Upload every extracted file (not the ZIP itself) to the
   same root of screamsoda/linguaflow, replacing the previous release.
2. Keep the current Render service and existing settings:
   - PYTHON_VERSION=3.12.11
   - LF_ALLOWED_ORIGINS=https://screamsoda.github.io
   - Build Command:
     python -m pip install -r requirements.txt && python server_models.py --bootstrap && python -m py_compile server.py
   - Start Command: python server.py
   - Health Check Path: /api/health
3. Wait for Render to deploy. Preparing new translation packs and voices
   may take considerably longer, especially OPUS archive conversion.
   No API key or browser/phone language pack is required. The weights are
   downloaded only to the server, not included in the source ZIP.
4. Check https://linguaflow-nx3y.onrender.com/api/health for version 2.5.12.
   Then reload https://screamsoda.github.io/linguaflow/ with Ctrl+Shift+R.
   The GitHub and Render versions must both be current.

## Translation changes

- English-to-Marathi now uses a pinned, compact Paar Indic translation model
  (17.7 MB int8 weights) rather than the old 2019 OPUS-MT model, which
  returned a KDE-style @ action artifact. Its beam search is slightly wider.
  The server detects obvious corpus markup, empty output, excessive repeated
  tokens and obviously wrong-script prose, retries with constrained decoding,
  and rejects remaining artifacts instead of showing or speaking them.
  This is not a guarantee of semantic correctness. Android may select a
  completely different translation engine; exact wording will differ.
- New server routes:
  - English → Tamil / Gujarati: Paar, distilled from IndicTrans2.
  - Tamil → English: Helsinki-NLP OPUS-MT dra-eng.
  - Gujarati → English: Helsinki-NLP OPUS-MT inc-eng, sharing the existing
    physical model used for Assamese → English. No duplicate weights.
  - English ↔ Khmer: experimental Helsinki-NLP eng-mkh/mkh-eng, using the
    native Khmer target prefix >>khm<< on the forward route.
  - Other source/target pairs can pivot through English when both directions
    are available. Pivoting can lose meaning.
- Published Khmer OPUS-MT benchmarks are notably weak. The small model is
  selected to fit the present server; it is not a production-quality Khmer
  translator. A more capable Khmer model likely needs a different runtime
  or larger server. The app labels these routes as experimental in results
  and audit. Do not rely on Khmer translations for consequential content.
- During build the original core translation tests must pass. The six new
  directions are downloaded and tested individually with meaning keywords.
  If a new optional check fails, the rest of the app still deploys. It
  reports the failed direction in build logs and Check server language
  support. The user's actual Marathi phrase, "testing speech all the time",
  also runs through the model in the build with no canned answer. A possible
  human reference is "सतत बोलण्याची चाचणी घेणे" (testing speech continuously).
  Do not assume matching script implies matching meaning.
- If necessary, LF_FAST_INDIC=0 restores the old forward models for entries
  with an older fallback. Tamil and Gujarati have no such old entries and
  retain Paar. There is no need to change this environment variable normally.
- Established translation paths and Chinese/Indic romanization remain.
  All 79 UI languages are audited. There are 52 selections (including
  English and the two Chinese script choices) with a server route, subject
  to model availability. Other languages may still need external providers,
  and Google/MyMemory can block or rate-limit cloud IPs. No external-provider
  cooldown bypass is attempted.

## Neural speech and speed

The five 2.5.10 models remain: MMS Assamese, Bengali, Marathi; Piper Bulgarian
and experimental Filipino. Added Piper Arabic (Kareem, Jordan), Vietnamese
(VAIS1000), Tamil, Gujarati and an experimental Khmer MMS voice (10 targeted
languages). The Piper runtime is 1.5.0; these newer voices need at least 1.5.

- Instead of constructing an ONNX voice model anew for each utterance, the
  server retains one isolated voice worker for up to 180 seconds between
  requests. It processes one request at a time; switching voice or loading a
  large translation model releases it. Container memory checks may also evict
  a voice. Small translation models can coexist with a warm voice only when
  conservative memory headroom allows. Neither inference engine runs at the
  same time. This is intended to reduce the next utterance's model-loading
  delay without storing every language model in RAM.
- Repeated audio is also cached in bounded RAM on the server and in the
  browser session (five-minute expiry; 4 MiB each). No disk audio cache or
  mandatory downloading of speech models. Playback controls (stop, pause,
  resume, speed) stay functional across the app.
- First speech after switching languages, idle expiry, or server wakeup
  may still be slow. Free Render CPU and memory can limit both synthesis
  and model retention. This release does not promise a particular latency.
- Playback status shows "ready in ... s", cold/warm/cached, model loading
  time (if applicable), and inference time. Render logs separately report
  model loading and synthesis times (no user text in runtime logs).
- If free-server memory pressure causes restarts, first use the matching
  browser/system voice preference, or set LF_KEEP_VOICE_WARM=0 to revert
  to one isolated synthesis process per request. A larger Render instance
  or local CPU deployment may be required for consistently low latency.
- Natural / automatic: neural server voices for these ten languages when
  verified; browser/system voices first for others. Neural failure is not
  silently replaced with synthetic eSpeak.
- Fast / prefer matching browser voice: uses a matching device/browser
  voice first; falls back to the appropriate server voice when unavailable
  or a native attempt ends prematurely. Browser voices vary in quality.
- Browser or system voice only: no server speech. Basic server voice:
  explicitly uses the less-natural eSpeak engine where supported.
  Offline/strict local speech always uses local system voices.
- Build checks generate two utterances using the persistent voice worker
  per language and mark support only after real non-silent WAV output.
  A single failed optional voice won't prevent the translation site from
  deploying. Check logs for PASS neural speech / WARNING.
- Audio quality, native pronunciation and latency on Render require actual
  listening/time tests. Tagalog uses Indonesian phonemization; Khmer voice
  is a community MMS fine-tune. Some models have noncommercial licenses;
  the model cards and notices are stored during download.

## Recommended tests

- In Settings → Translation settings, select Online only (no device packs).
  Verify Test connection and Check server language support. Check both English
  directions for Tamil, Gujarati and Khmer individually. Khmer is experimental.
- Translate "testing speech all the time" to Marathi. Compare its meaning
  with the reference above, not Android's exact phrasing; it must not contain
  @ action or UI placeholders.
- In Settings → Speech playback, select Natural / automatic, uncheck Require
  on-device speech, and click Check natural voice status (ten entries).
  Listen to samples. Switch to Arabic and Vietnamese and translate new phrases.
- For timing, translate and listen to a short sentence, then immediately
  translate and listen to a DIFFERENT sentence in the same language.
  Look at cold/warm, model load, synthesis and total time above the result.
  Listen to the same sentence again to check the audio cache. A cache hit
  cannot establish how fast a new utterance is.
- Repeat with Fast / prefer matching browser voice if the natural cloud
  voice is too slow. Use the pronunciation you prefer. Stop should cancel
  playback and pending browser requests; an already-running server worker
  may finish the initiated synthesis.
- Direct health/diagnostic pages:
  https://linguaflow-nx3y.onrender.com/api/health
  https://linguaflow-nx3y.onrender.com/api/diagnostics
  https://linguaflow-nx3y.onrender.com/api/speech

## Tests and deployment limits

Local regression checks:
    python -m unittest discover -s tests -v
    node tests/test_client.cjs
    node tests/test_speech.cjs
    node tests/test_prefetch.cjs
    node tests/test_romanization.cjs

28 Python tests and four JS suites passed, including actual mock child
process audio framing, worker reuse, memory guard, audio cache, markup
retry, bidirectional routes, offline isolation and playback cancellation.
All inline scripts checked for valid syntax. Test WAV and mocked
translations verify plumbing, not actual linguistic quality or runtime
latency. The new model weights/native inference libraries could not be
run in this environment. Render build checks must verify real models.
If a voice or new route fails only its own optional smoke test, inspect
Render's warning logs rather than assuming every language is now ready.

For local Windows operation, optional START_WINDOWS.bat uses Python. To run
independent engines locally, install dependencies and bootstrap with Python
3.12, which downloads weights to that computer instead of Render.
Speech recognition continues to depend on the browser recognizer, distinct
from neural speech synthesis. Romanization remains approximate in several
scripts and is omitted for Latin-only text.

## Model credits

- Paar (Udgam Labs, Apache-2.0): https://huggingface.co/collections/udgamlabs/paar
  https://huggingface.co/udgamlabs/Paar-en-mr
  https://huggingface.co/udgamlabs/Paar-en-ta
  https://huggingface.co/udgamlabs/Paar-en-gu
  https://huggingface.co/udgamlabs/Paar-en-as
  https://huggingface.co/udgamlabs/Paar-en-hi
  https://huggingface.co/udgamlabs/Paar-en-bn
  Distilled from IndicTrans2 (Gala et al., 2023, arXiv:2305.16307).
- Helsinki-NLP OPUS-MT / Tatoeba (Apache-2.0):
  https://huggingface.co/Helsinki-NLP/opus-mt-inc-en
  https://huggingface.co/Helsinki-NLP/opus-mt-dra-en
  https://huggingface.co/Helsinki-NLP/opus-mt-en-mkh
  https://huggingface.co/Helsinki-NLP/opus-mt-mkh-en
  https://huggingface.co/Helsinki-NLP/opus-mt-en-mr
  https://huggingface.co/Helsinki-NLP/opus-mt-mr-en
- Argos Translate: https://github.com/argosopentech/argos-translate
- Meta MMS-TTS, native-script ONNX exports by naklitechie (CC BY-NC 4.0):
  https://huggingface.co/naklitechie/mms-tts-as-ONNX
  https://huggingface.co/naklitechie/mms-tts-bn-ONNX
  https://huggingface.co/naklitechie/mms-tts-mr-ONNX
- Khmer MMS: KrorngAI/Meta AI, ONNX export by VanNet2003, CC BY-NC 4.0:
  https://huggingface.co/VanNet2003/mms-tts-khm-onnx
- Piper voice repository: https://huggingface.co/rhasspy/piper-voices
  Bulgarian Dimitar (CC0 dataset), Arabic Kareem (see dataset/model card),
  Vietnamese VAIS1000 (CC BY 4.0 dataset), Tamil & Gujarati Google voice
  (see model cards and dataset terms). Runtime GPL-3.0-or-later.
- Filipino Piper voice CC BY-NC-SA 4.0, Ihor Shevchuk, Ridhesh Bhati data:
  https://huggingface.co/IhorShevchuk/piper-voice-tl-filipino
- Piper runtime: https://github.com/OHF-Voice/piper1-gpl
- ONNX Runtime: https://github.com/microsoft/onnxruntime
- eSpeak NG: https://github.com/espeak-ng/espeak-ng (GPL-3.0)
- OpenCC, pypinyin, pykakasi, AnyAscii (see package license notices).
