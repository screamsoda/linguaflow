# LinguaFlow Web 2.5.21 — automatic translator & animated verb lessons

## Changes in this release
- **Translator:** type or dictate; translation begins automatically after a short typing pause (500 ms), and immediately after either language changes. No Translate button. Speak Translation reads the current result, then toggles to Stop playback. Stale replies cannot replace the current language/text pair. Retry translation appears only after a failed request. Provider speed and availability are unchanged; network or model preparation can still take time.
- **Multi-Language translator:** choose up to six destinations; five remain preselected by default. Translate into selected languages and the individual speech tests remain available.
- **Visual learning → Common actions:** 24 original looping GIFs in Movement, Daily life, Speech & thinking, and Feelings, with the current source/destination labels, relevant Romanization, Listen and playback speed. Previous/Next and category selection are supported. Common vocabulary is bundled in 12 languages and other languages use the app's existing translator. The illustrations for mental states intentionally use symbolic visual cues, not literal observations. The 24 GIFs add less than 1 MB to the app; only the current image is loaded. No extra recognition model, API key or subscription is required.
- GIFs are served as local assets and cached individually by the service worker when available; Android and Quest assets are bundled. First access to an uncached image on the web needs connectivity. Deploy the whole folder, including actions/.

## Previous release documentation (historical)
# LinguaFlow Web 2.5.20 — expanded photo learning

## More objects and actions (new)
- Open Learn → Visual Learning → Use my photo. Quest: open Lessons first. Choose the languages and take or upload a photo as before.
- Recognition mode defaults to **More objects & actions**. A fast 80-category COCO-SSD detection pass appears first; the optional ImageNet MobileNet v1 0.50 classifier examines up to five regions and MoveNet checks the posture of up to two detected people. Choose **Fast · standard objects** before Analyze / retry to run exactly the original detector, without loading the extra models.
- Solid numbered outlines indicate detections. Dashed outlines and ? labels are likely matches to cropped regions, not exact object boxes. Classification has 1,000 possible ImageNet labels, many are fine-grained, and some overlap the 80 standard categories; it does NOT provide 1,000-category box detection. Results are confidence-filtered and can be mistaken.
- Select **Inspect an area**, choose Small or Large, then point/click an item, including objects without a box. A focused crop is classified, and a plausible result is added to the interactive list. Tap names to hear the target language, and save/share results. Try tighter crops if the app cannot identify something.
- **Describe the photo** includes cautious action/posture clues in both languages, e.g. a person appears to be sitting or standing, a raised hand, or a hand near a phone, book, cup, computer, bicycle, racket, ball, food or utensil. These use visible joints and detected object positions. A still image cannot prove motion, actions, attention, identity or intention. No action is invented if the pose or contextual evidence is insufficient. Not a general-purpose vision-language captioning model.
- The two new models and labels add roughly 10 MB uncompressed to the package and load only when requested. Inference stays in the background worker; no photo upload or recognition API key. The detail pass has a soft 9-second analysis budget (model loading and a single in-flight inference may exceed it). Cancel retains completed standard results. No changes to continuous audio translation or other feature performance. Browser first-use asset downloads may take longer.
- Recognition works with bundled/cached files. Translation and text-to-speech use existing language engines and voices. Common new labels and posture phrases are built in for English, Spanish, French and German; other languages use the chosen translation engine. No new external API or server dependencies.
- Tests: actual CPU inference on the existing sample scene identified a person sitting, and recognized a lamp and bookcase from cropped regions. UI and regression tests are in tests/. Native camera and on-headset performance still require device testing.

Deploy the full project including photo-model/ to GitHub/Render. Keep your existing build and start commands. Health endpoint should report 2.5.20.

## Previous photo-learning release (historical)

## Visual learning: Use my photo
1. Open Learn → Visual learning → **Use my photo** (Quest: open Lessons first).
2. Select source and destination languages. Choose a saved JPEG/PNG/WebP image, or select **Take photo**. Allow camera access when asked. On phones the system camera provides a viewfinder; on Quest a supported passthrough color camera takes one image after a brief warm-up. The preview is displayed inside LinguaFlow. Tap Clear photo to remove the active photo.
3. The complete recognition model and engine (~22 MB uncompressed) are included. Prepare recognizer warms it before selecting a photo. On Android/Quest, files are part of the APK; on Web, the browser retrieves them from the hosted photo-model folder and caches them when supported. Offline photo recognition can use bundled or cached model files. Offline translation and voices have their own language requirements. The model is loaded only when this feature is used and reused for subsequent pictures while open.
4. The lightweight COCO-SSD detector supports about 80 common object categories. Boxes are mapped to the photo's proportions and selectable, including a separate numbered list for overlapping/small objects. Select a box to see the source and destination name, Romanization when relevant, and hear the destination pronunciation. The confidence selector trades coverage against false positives. Tap Analyze / retry after changing it.
5. The app automatically generates a bilingual description from what the model detected and their left/center/right locations. Tap Describe the photo to return to it. This is an object-grounded description, **not** a general scene/action captioning or identity-recognition model. It can miss or misidentify objects, and cannot identify arbitrary brands or every item. Do not depend on this feature for safety-critical recognition.
6. Use Listen source, Listen destination, Listen to both descriptions, speed, Save to notes or Share translation. English, Spanish, French and German object labels and descriptions are built in. Other languages use your chosen translation engine and cache successful translations using the existing scene cache. A compatible voice is needed to speak them.
7. The image and pixel data stay in memory on your device; the photo recognition worker imports public model resources, performs inference locally, and does not receive an Android native bridge. The only content sent to online translation services is recognized vocabulary or the generated text. No recognition API key, Windows computer, or new server-side AI model required. Photos are not attached to exported notes or backups. Clear or leave the photo feature to release the image, worker, and camera.

Web camera requires HTTPS or localhost, browser support, and camera permission. Native file picking requires an installed system document picker. Quest camera support requires a compatible Quest 3/3S Horizon OS passthrough camera API, camera permission and enabled passthrough; if the device does not expose a readable camera, choose a saved photo from Downloads. The new camera path never records video or accesses another app's protected contents. The existing 12 illustrated scenes, notes, maps and messaging features remain.

Recognition technology: TensorFlow.js 4.22.0 and COCO-SSD 2.2.2 (Apache-2.0), lightweight MobileNet v2 SSD public model. Runtime and model resources are bundled in photo-model/ with license, provenance and checksums; pinned public URLs are an online fallback if packaged copies are unavailable. WASM backend with CPU fallback. No third-party script is imported into the native app's main WebView; the dedicated Blob worker handles inference. photo-vision-worker.js is the reviewable source, also embedded in index.html so WebView does not depend on a separate intercepted worker request.

## Previous Web deployment instructions
Replace the existing web files in GitHub, redeploy Render, check /api/health reports 2.5.19, and reload. Keep the existing build command, start command and Python version. Recognition uses device CPU/WASM instead of Render's translation CPU. The existing server translation routes are unchanged.

## Previous release notes (historical)

# LinguaFlow Web 2.5.18 — visual learning, notes, messaging and maps

## New features
- **Practice → Points of Interest:** restored interactive geographic tiles for the selected attraction; pan by dragging, zoom with +/−, reset to fit all locations, or tap the legend. Co-located markers spread apart with leader lines. The bundled world map, guide and photos remain offline. Geographic tiles require internet; unavailable tiles show the labeled offline coordinate diagram. In offline-only translation mode no geographic tile requests are made. Map © OpenStreetMap contributors (https://www.openstreetmap.org/copyright). Tiles use normal browser caching and are requested only for the visible view, not bulk downloaded. Subject to provider availability; positions approximate, not a route.
- **Learn → My notes & expressions:** create and edit a note, assign a category, search, delete, import UTF-8 .txt/.csv/.tsv (as a text document, or one note per nonempty line), or restore a LinguaFlow JSON backup, preserving existing notes. Export one note or all notes as text, or all as JSON. Notes are local and editable offline, not synced. Edits autosave; storage failures are reported. Export regularly because clearing browser/app data removes notes. Up to 500 notes / 1.5 million serialized characters. Also save translations, scan results, words and short expressions.
- **Share translation:** a draft preview with system share, SMS, WhatsApp, Messenger and copy. Native devices use Android intents with text payloads and a chooser fallback; web uses OS Web Share when supported, WhatsApp click-to-chat or a mobile SMS composer. Messenger support on web depends on OS sharesheet. Nothing is sent automatically; choose a recipient and confirm within the messaging app. Quest requires a compatible installed app; a chooser or clipboard is the fallback.
- **Learn → Visual learning:** 12 bundled photographic educational illustrations (AI-generated), 77 labeled object/action hotspots and scene descriptions. Tap an object/action to hear the destination-language term; separate bilingual text/listen buttons, speed control, description playback, notes and sharing. English, Spanish, French and German glossary and descriptions included. All other languages use your selected engine and cache successful translations for reuse offline; fresh translations need online access or a supported installed offline pack. Speech needs a supported local/server voice. Romanization only where applicable. Scenes are static illustrations showing visible actions, not animated video.

## Update the hosted web edition
Replace the repository's existing web root files with this ZIP, including index.html, server.py, sw.js and the matching JS modules. Keep the existing Render build command, start command and Python 3.12.11. Redeploy the latest commit, check /api/health reports 2.5.18, reload the app. Normal shell caching supports viewing notes and scene images offline after the app has loaded; notes are stored per origin/browser profile.

## Previous release notes (historical)

# LinguaFlow Web 2.5.17 — responsive translation

## New in 2.5.17

- Short text in the single, multi-language and live translators attempts the existing keyless Google endpoint directly from the browser for up to 3 seconds. This may avoid a sleeping/slow Render instance; it respects CORS, capture policy, redirects and provider throttling. On failure, the direct route cools down for 90 seconds and the established server and external fallback remain available. Online mode still needs no device pack. A direct request sends the entered/recognized text to Google, just as the prior proxy fallback did; offline mode never uses this route.
- The five-language translator displays text and enables Listen/Play as soon as each language finishes; romanization no longer delays displaying the translation. Per-language provider, elapsed time, server load time and queue time make bottlenecks visible. Speculative voice generation is off by default (can be enabled in Settings); CPU time is reserved for translation until Listen is requested.
- Server output removes SentencePiece boundary markers and rejects clearly corrupt Unicode and excessive untranslated Korean in English. Korean-to-English uses beam size 2, with the existing invalid-result retry; quality varies with model and source transcript. This does not guarantee a correct translation.
- Common English target models for French, German, Italian, Portuguese, Japanese and Korean are optionally staged during the Render build, not downloaded by users. The build skips unavailable optional routes rather than breaking core translation. This increases build duration and model disk use but avoids many first-use downloads.
- Server responses expose queue, model load, inference and total time. The /api/diagnostics result shows resident model directions and translation threads.
- Default free-service behavior still keeps one model resident with one inference thread to avoid exhausting memory. On a larger Render instance (e.g. at least 2 GiB), optionally set LF_MODEL_CACHE_SIZE=3 and LF_TRANSLATION_THREADS=2 in Environment. The bounded LRU model cache uses measured memory headroom and evicts models when needed; voice work may also release the resident models. Do not raise these variables on the free 512 MiB service. No paid API or Windows computer is required.
- Render free service itself can have about a one-minute cold start. If direct browser requests are blocked, this build cannot remove a hosting cold start or guarantee real-time inference on a free CPU. Direct results are experimental and provider-dependent.

## Deploy and test

1. Extract the ZIP; replace the web root files in your existing GitHub repository (including server.py, server_models.py, index.html, sw.js, speech-playback.js, local-translation.js and translation-worker.js).
2. Keep the current Render build command: python -m pip install -r requirements.txt && python server_models.py --bootstrap && python -m py_compile server.py
3. Keep the start command python server.py, PYTHON_VERSION=3.12.11, and current allowed origins. Deploy the latest commit. Check /api/health returns version 2.5.17. Reload the site.
4. Test a short English sentence into five languages in Online mode. Observe each card's engine and timing. In Settings leave speculative voice preparation off. Repeat the same sentence, then a different sentence. A fast browser path may work without depending on Render. If it cannot, the server remains the fallback.
5. For accurate measurements, first allow Render to wake; compare model load, server queue and inference times. If server inference remains several seconds per phrase, a larger always-on host is recommended for continuous translation.
6. Verify Quest v1.2.4 with the same Korean video. This server version is backward-compatible with the earlier Quest clients.

Validation: Python unit and real local HTTP contract tests with mocked inference, JavaScript feature and provider tests, and syntax checks. No production Render or real model inference benchmark was performed here.

## Previous release (historical)

# LinguaFlow Web 2.5.16 — expanded neural voice server for Quest

## New in 2.5.16

Adds Piper neural German (Thorsten), Spanish (Davefx), Hindi (Pratham) and Mandarin Chinese (Xiao Ya) with Chinese Traditional text converted to Simplified for Mandarin speech. Existing Assamese, Bengali and other voices are unchanged. These are candidate voices: the Render bootstrap downloads each pinned model and runs real WAV smoke tests. A failed optional voice is reported, not substituted silently or allowed to block translation deployment. Hindi and Mandarin datasets include non-commercial terms; use personally and consult model cards before redistribution/commercial use. The Korean-to-English server route is also prepared and smoke-tested when available at build time.

Replace GitHub root files and redeploy Render. Keep the existing build command: python -m pip install -r requirements.txt && python server_models.py --bootstrap && python -m py_compile server.py (the bootstrap already invokes neural_speech.py). Confirm /api/health gives 2.5.16 and /api/speech lists the new voices as ready. Each new model downloads about 60 MB on Render, not on Quest. No API key required. Actual speech and translation model downloads and inference were not run in the development workspace. The Render build performs these checks.

## Previous releases

## New in this release

### Practice: 200 Word Test
Choose source and destination languages, then Practice → 200 Word Test. Four sections of 50 words move from essentials to advanced vocabulary. Start one section, optionally shuffle the questions, choose among four distinct destination-language answers, and review the immediate right/wrong feedback and highlighted correct answer before pressing Next. Listen to the source and correct answer. Each section has its own score out of 50. English, Spanish, French and German word banks are built in; the other languages use the selected translation engine. Failed entries can be retried; the test requires all 50 translations rather than silently using incomplete questions. Word equivalents are common meanings, not an exhaustive dictionary.

### Practice: Points of Interest
Select a marker on the 50-place world map, search by name or location, or use the dropdown. The selected attraction has an interactive local map with approximate sub-attraction pins, visitor Q&A, description and history, and Wikimedia Commons free-image lookups with attribution and license links. Translate and listen to each Q&A or the history using the selected language pair. Maps and photos need internet access and availability from OpenStreetMap / Wikimedia. World land geometry: Natural Earth (public domain). Local maps © OpenStreetMap contributors (https://www.openstreetmap.org/copyright). Images are loaded only for the chosen venue and may be unavailable from the source. These are general practice guides, not live booking information, precise navigation or opening hours. For Disneyland see https://disneyland.disney.go.com/lightning-lane-passes/ (the old FastPass program is no longer offered).

### Scan and Translate: continuous text capture
Choose the OCR script via the source language, the target language, and optionally Auto-detect source language. Auto-detect identifies the language of successfully recognized text; it is not universal script detection. Choose Live scan screen (bottom third for subtitles, or full frame) or Live scan camera. Grant capture permission, point the camera at text or share the desired window/app/screen. Pause and resume without re-requesting permission; Stop releases capture. Save source + translation produces a timestamped text file in source/target/romanization order. Consecutive identical text is suppressed; logs are capped at 3,000 entries per session and the app asks before replacing the transcript. Only recognized text is sent for online translation; images and camera video are processed locally. OCR and translation are successive tasks and therefore have latency; fast-changing subtitles may be missed. Capture-protected video/screen content cannot be read.

**Web:** deploy this whole version (not only index.html) to Render and GitHub Pages, especially the new server endpoint and Python dependency in requirements.txt. Use HTTPS, Chrome or Edge when possible, allow the browser to capture a tab/window/screen or camera. A prerequisite is the Tesseract OCR language-data load (automatic, internet on first use). Browser language identification uses the local browser LanguageDetector if available, the server /api/detect endpoint online, and the existing provider fallback. Short captions may be ambiguous. Screen sharing and document Picture-in-Picture are browser/OS-dependent; Floating captions opens an always-on-top Document Picture-in-Picture window if supported, otherwise a normal popup. It does not inject subtitles on YouTube or bypass protected content. In offline-only mode online detection is not used.


## Retained Short Expressions feature

Open **Learn → Short Expressions**.
All 78 supplied expressions are in order. “Useful short statements” is a
heading, not an expression. Select the source and destination language using
the common language bar. English, Spanish, French, German, Hindi and Arabic
have built-in expressions; other languages use the existing translation
providers, with successful text cached and retry available. Translations in
the built-in bank use common conversational wording; gender and formality
can vary. Romanization is shown only for non-Latin text when available.

Use the Listen button on either side, or choose Destination, Source, or Both
and press Play all. The current expression is highlighted. Pause/Resume
preserves the list position; browser and fallback server audio resume in
place, while Android system speech resumes at the last word range when
available or repeats just the current expression. Stop resets playback.
Speed (0.5×, 0.75×, 1×, 1.25×, 1.5×) applies to the next new phrase.
Play available explicitly skips failed translations if the provider could
not load the entire lesson. No API key or desktop companion is needed.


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
4. Check https://linguaflow-nx3y.onrender.com/api/health for version 2.5.16.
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

## 2.5.15 — bundled travel guide and live scan improvements
- 50 travel destinations and 103 named sub-sites, with 118 distinct packaged JPEG photographs and in-app credits. Where a matching sub-site photograph is unavailable, a related area picture is labelled; no remote photo search is required. All guide text, locations, maps, and photos are part of the app. The local map is a relative-location schematic, not a street map.
- English, Simplified Chinese, and Traditional Chinese guide Q&A and descriptions are bundled, including tone-marked Pinyin. Other language pairs translate questions and answers separately through the existing translation service; translation quality and availability vary. Bundled Chinese is machine translated and Pinyin is generated; it is not a certified translation.
- Live OCR: select the actual video tab/app, choose its source language, and use subtitle-band/custom crop to isolate captions. Web preview, confidence filtering, contrast mode, and independent translation queue. Android/Quest report permission and frame status; capture and translation run independently. Auto-detection uses the selected language as a hint for short captions.
- Clear captured text works during or after a continuous scan; clear scanned text resets manual OCR. Save any transcript you want to keep first. Screen sharing and camera access depend on OS and browser/device permissions; protected video may not be capturable.
