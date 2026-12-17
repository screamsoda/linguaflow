# LinguaFlow Web 2.5.8 — Marathi coverage and online performance

This release continues the 2.5.7 independent online engine. It adds official
English ⇄ Marathi neural translation models, pre-installs English ⇄ Hindi
models, uses faster decoding and reports request/server elapsed time. All six
English/Spanish/Hindi/Marathi directions are prepared and smoke-tested on
Render during deployment. No browser language downloads or API keys are needed.

## Upgrade the existing Render deployment

**Keep the existing settings from 2.5.7.** No new service, environment
variable or build command is required. Upload the extracted release files
to the existing repository. Render's build will install the models on the
server, including converting the two official Marathi models to int8.

1. Extract the ZIP. Upload the files INSIDE it to the root of the existing
   GitHub repository `screamsoda/linguaflow` (replace the same-named older files).
   The `tests/` folder is optional for deployment; preserve other repo settings.
   Include `requirements.txt`, `server_models.py`, `server-models.json` and
   `.python-version` if your upload UI permits hidden files. The explicit
   PYTHON_VERSION environment setting below also works. The old `bridge.js`
   is no longer used. Do not upload the ZIP itself.
2. In Render, open the existing `linguaflow` web service → Settings →
   Build & Deploy. Verify the **Build Command** remains:

       python -m pip install -r requirements.txt && python server_models.py --bootstrap && python -m py_compile server.py

   Keep the **Start Command**:

       python server.py

   Keep the **Health Check Path**:

       /api/health

3. In Render's Environment tab set:

       PYTHON_VERSION=3.12.11
       LF_ALLOWED_ORIGINS=https://screamsoda.github.io

   The second variable may already be set; keep it if the exact origin is
   correct (no repository path or trailing slash). The bundled render.yaml
   declares these settings for Blueprint users, but a manually created
   existing service needs the changes in its dashboard.
4. On Render, use Manual Deploy → Clear build cache & deploy (or Deploy latest
   commit if that option is unavailable). Wait for the build to finish.
   The build fetches four official Argos packages (Spanish and Hindi in
   both directions) and two official OPUS-MT archives (Marathi in both
   directions). It converts the Marathi archives using CTranslate2 on
   the build machine. This can take several minutes. It is not a client
   language-pack download.
   Build logs must contain six real translation PASS messages:
      PASS independent online engine: en → es
      PASS independent online engine: es → en
      PASS independent online engine: en → hi
      PASS independent online engine: hi → en
      PASS independent online engine: en → mr
      PASS independent online engine: mr → en
   followed by "Server translation build checks passed".
   A model/inference failure deliberately fails the build rather than
   silently declaring the deployment ready. If deployment fails, do not
   assume version 2.5.8 is working; send the first error in Render's log.
5. Open https://linguaflow-nx3y.onrender.com/api/health
   Expected: {"app": "LinguaFlow Web", "version": "2.5.8"}.
   Open https://linguaflow-nx3y.onrender.com/api/diagnostics and check
   serverEngine.dependenciesAvailable, coreInstalled and buildVerified are
   true. Health alone does NOT validate translation.
6. Open https://screamsoda.github.io/linguaflow/ and hard refresh (Ctrl+Shift+R).
   In Settings → About, verify 2.5.8 Web. Select Settings → Translation
   settings (formerly Offline translation). Select **Online only (no
   downloads needed)**. Do not open the optional offline download section.
   Click **Test connection**, then **Test online translation** (optional; this sequentially tests six distinct models and may take a while). The second
   button bypasses all caches, local packs, vocabulary shortcuts, Google
   and MyMemory; it checks six real sentences covering both directions for Spanish, Hindi and Marathi.
7. Once both tests pass, try any fresh sentence in Translate text & voice,
   e.g. "We are taking the children to school tomorrow." Choose English →
   Spanish, Hindi and Marathi and then reverse each direction. The translation status should
   show "LinguaFlow server (CTranslate2)" or a successful session cache entry.
   The same shared provider is used by the five-language translator,
   live captions, vocabulary, stories, conversations, scan translation,
   and other online translation/learning features.

## Online architecture and coverage

- **Online only** is the default for new users. It uses the independent
  LinguaFlow server, then the existing hosted Google and MyMemory endpoints
  if the independent engine is unable to complete the request.
- **Automatic** now also prioritizes online engines. Only a previously
  prepared offline model may be used if online translation fails. It does not install new browser packs or models. Previously opted-in
  models may need to restore evicted cache assets; Online only never uses
  the browser model engine.
- **Offline only** and optional browser pack/model buttons are retained
  for later testing. They are not part of the online diagnostic.
- The independent engine uses official OPUS-MT Marathi models from Helsinki-NLP, plus official Argos Translate packages from
  https://data.argosopentech.com/argospm/v1/ with CTranslate2 int8 CPU
  inference and SentencePiece tokenization. Only a single translation
  model is resident in memory at a time to accommodate small cloud
  instances. The primary manifest selects compact fixed model versions,
  including the 83 MiB versions for both Spanish directions. Hosting
  data fallback is the official https://argos-net.com/v1/ service;
  model retrieval is not a third-party inference service.
- The manifest lists 96 direct directions, including English and 47
  other app languages in both directions. If a direct pair is not in
  the catalog, the server can translate through English where both
  directions exist. Pivoting can reduce translation accuracy. Other
  supported models are downloaded automatically **by Render** on first
  use; the browser shows a preparation message and retries. This can
  take minutes. No model files are downloaded to the browser. The compact
  catalog does not include Assamese, Khmer, and various other languages;
  those still use online Google/MyMemory fallbacks. A dependable independent
  online solution for all 79 languages would require broader models and
  more hosting resources or a supported translation API.
- Free Render instances have limited RAM and CPU and may spin down.
  The implementation deliberately uses one CPU inference session and one
  model download at a time, with a bounded server model directory. If a
  runtime model loads too slowly or the service reports excessive memory
  usage, inspect Render logs. No guarantee of free hosting capacity or
  external provider uptime is made. Models prepared at runtime may need
  to be prepared again after a restart; bootstrap models are built with
  each deployment.
- The server now translates in small sentence batches and defaults to
  beam size 1 for quicker decoding. This can reduce translation quality
  relative to beam search; if quality matters more than speed, set
  LF_BEAM_SIZE=2 in Render's Environment and restart. The server still
  uses one CPU thread and one loaded model at a time for memory safety.
- The UI reports total request time and server time. The latter covers
  queueing, model loading and inference, not network transfer or hosting
  wake-up. A cached answer reports zero server time. Try a different
  sentence with the same language pair after the first to measure a
  warm model, rather than measuring the translation cache.
- Hindi and Marathi have an approximate local Devanagari spelling
  transliteration (not exact pronunciation, e.g. inherent vowels may
  not be spoken). It does not call Google for ordinary Devanagari text.
  English and identical romanizations remain hidden.
- Romanization, browser speech services and automatic OCR language
  detection have separate constraints from text translation. For scanning
  text, manually selecting a source language avoids the existing online
  language-detection dependency. Enhanced OCR and older learning features
  have been preserved.
- Model files and source code are not served by the Python static web
  server. Translations are submitted as JSON POST to the user's server
  and cached briefly in bounded RAM only. Existing external fallback
  requests may send text to those providers; avoid confidential input.
  The public server has concurrency and cache limits but no user
  authentication. Higher-traffic public deployment requires stronger
  rate limits/authentication.

## Optional local Windows use

For GitHub/Render usage, none of the following is required.
As in earlier versions, extract the ZIP, close the old server, and run
START_WINDOWS.bat (Python 3 required), then use http://127.0.0.1:8766/.
The old Google/MyMemory fallback still works when those providers accept
local requests. To use the new independent engine without relying on
the cloud, optionally install Python 3.12 and run these in the extracted
folder (this DOES download model files onto the Windows computer):

    py -3.12 -m pip install -r requirements.txt
    py -3.12 server_models.py --bootstrap
    py -3.12 server.py

Alternatively, set the server address in the local site's settings to
your Render HTTPS URL and configure Render CORS for the app origin if
needed. Settings are origin-specific; use the GitHub Pages site for the
normal online workflow.

## Tests and verification

The supplied tests use actual local HTTP requests and mocked model
inference/upstream services; they do not request any browser packs:
    python -m unittest discover -s tests -v
    node tests/test_client.cjs

Passed test coverage: version and diagnostics, CORS, model route selection,
binary archive guardrails, model invocation contract, independent online
endpoint, cache bypass, preparation/busy state handling, blocked third-party
fallback, online-first/no-pack browser routing, offline network isolation,
and the existing default GitHub backend. Inline JS and Python syntax passed.

The build environment could not fetch/install the external native model
dependencies or download the large model archives. Actual neural
inference, free Render runtime memory, live deployment and full browser UI
have NOT been verified here. The mandatory Render build smoke test and
explicit online translation diagnostic are designed to validate the real
engine before relying on it. Do not use the green health response alone.

References:
- Argos project: https://github.com/argosopentech/argos-translate
- Official model archive list: https://data.argosopentech.com/argospm/v1/
- Official Marathi model cards: https://huggingface.co/Helsinki-NLP/opus-mt-en-mr and https://huggingface.co/Helsinki-NLP/opus-mt-mr-en (Apache-2.0)
- OPUS-MT conversion: https://opennmt.net/CTranslate2/guides/opus_mt.html
- CTranslate2 CPU quantization: https://opennmt.net/CTranslate2/quantization.html
- Render Python version: https://render.com/docs/python-version
