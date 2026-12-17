# LinguaFlow Web 2.5.6

This is a web-only update to 2.5.5. Existing translation, language-learning, speech,
conversation, scan/OCR, vocabulary and grammar features are retained.

## Recommended: use your existing GitHub + Render deployment

1. Extract this ZIP. In your existing GitHub repository (`screamsoda/linguaflow`),
   upload **the files inside the ZIP**, not the ZIP itself or an extra subfolder.
   Replace the existing files. The legacy `bridge.js` is no longer used and may
   be deleted. Do not replace/delete unrelated repository configuration.
2. Commit the changes to the branch that GitHub Pages and Render are configured
   to deploy. Keep the existing Render service. Wait for both deployments.
   Render's existing commands stay the same:
   build: `python -m py_compile server.py`; start: `python server.py`;
   health path: `/api/health`.
3. Open https://linguaflow-nx3y.onrender.com/api/health and verify version 2.5.6.
   Then open https://screamsoda.github.io/linguaflow/ and hard-refresh with
   Ctrl+Shift+R. Check Settings → About for 2.5.6 Web.
4. Settings → Offline translation → Translation server: the Render origin is
   now the default for your GitHub Pages hostname. Existing saved server
   overrides are retained; if needed, erase the address and Save server to
   restore the default. Test connection verifies the server, **not** translation.
   Test translation actually translates a sentence using the selected mode.
5. Select Automatic mode. In recent desktop Chrome, choose English → Spanish
   in Browser language packs and click Download selected pair. To translate
   Spanish → English, click Reverse direction and Download selected pair again.
   Test translation should now report the browser language pack when available.
   Download more directions as needed; the pair selector is independent of the
   ordinary translation screen. No API key is needed.

The Render service itself can also serve the whole website at its HTTPS root.
Existing LF_ALLOWED_ORIGINS should be https://screamsoda.github.io (no slash or
repository path). The bundled render.yaml has that value. For other hosts,
change it to the exact allowed origin(s), comma-separated.

## Run on Windows without hosting
Extract all files, close the old server, run START_WINDOWS.bat (Python 3
required) and open http://127.0.0.1:8766/. Do not open index.html as a file.
The health check is http://127.0.0.1:8766/api/health.

## Translation engines
- **Automatic** (default): use previously prepared on-device translation
  when possible; otherwise try Google and MyMemory, and then try local
  translation. The provider can be inspected in Settings.
- **Online only:** use the online providers; no local neural fallback.
- **Offline only:** only built-in vocabulary and on-device translation;
  no online translation or online romanization requests.
- **Browser language packs:** use the browser's native Translator API where
  available. Browser/device support and available directions vary. Browser
  storage and model installation are managed by the browser. The app remembers
  prepared directions locally; clearing site data or a browser pack can make
  those directions unavailable. If the browser requires user activation again,
  revisit Settings and press Download selected pair.
- **Optional multilingual NLLB:** click Download multilingual model and confirm
  the large download. No per-language download is necessary for this engine.
  It uses quantized Xenova/nllb-200-distilled-600M with Transformers.js 3.8.1
  in a dedicated worker, and maps all 79 displayed language codes (including
  Assamese, Tagalog and Khmer). The model is CC BY-NC 4.0: personal/non-commercial
  use only. Review https://huggingface.co/Xenova/nllb-200-distilled-600M.
  About 900 MB–1 GB of assets; allow several GB of RAM and disk space. Use Wi-Fi
  and a desktop/laptop. Inference can be slow without GPU acceleration; the
  current build uses WASM for compatibility. This is a machine translation
  model, not a conversational AI. The first download runs a sample translation
  before marking it prepared. Browser cache may be evicted; if missing, prepare
  it again. The model is optional, and is NOT embedded in this ZIP.
- The app shell and pinned translation runtime are cached by a service worker
  for offline use after initial online loading. Browser model storage may be
  evicted; check offline mode while still able to reconnect. Offline speech,
  OCR language data and romanization remain separate; local translation does
  not guarantee they are available for a language. Scan auto-detect continues
  to depend on online detection; explicitly select the source language offline.

## Why the cloud error occurred
A valid /api/health response proves the Render process is running, not that
Google/MyMemory accept requests from its IP. Upstream services may still
reject requests, redirect to a consent page, or rate-limit a shared IP.
2.5.6 retains the HTTPS/host/path allowlist and intentionally does not follow
arbitrary redirects. It reports blocked providers and respects Retry-After
and cooldowns rather than repeatedly retrying blocked requests. Successful
translations are cached in bounded memory (not saved to disk by the proxy;
the proxy cache expires after 10 minutes). The browser session cache can be
cleared from Settings. Cloud hosting may still cold-start. No guarantee is
made for free online provider uptime or translation accuracy.

Translation text is sent to online providers in Online mode and when Automatic
falls back online. Offline only keeps translation requests on the device.
Browser speech has separate privacy/availability constraints. The public
proxy is not authenticated; it has bounded upstream concurrency, but a
public/high-traffic deployment should use additional hosting-level rate
limits or authentication.

## Validation
Python mocked upstream tests: allowed redirect policy, health/version, CORS,
rate-limit/cooldown, and cache verified. JS syntax and isolated routing tests:
GitHub default backend, cooldown, online path, offline-only isolation, browser
pack fallback and all displayed model language mappings verified with mock
engines. Actual Render upstream access, browser-native pack download,
approximately 1 GB model inference and full interactive browser UI were not
verified in the build environment. The included connection/translation test
and model self-test allow you to verify these on your own system.
