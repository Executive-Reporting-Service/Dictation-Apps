# ERS Dictate & Whiskers

Two Windows voice apps on one shared core, both built on **Underdog Bark 3.0** speech recognition, running fully on the PC.

| | ERS Dictate | Whiskers |
|---|---|---|
| For | Executive Reporting Service office staff | CJPaws (nonprofit) |
| Modes | Dictate · Email · Reply to email · AI prompt builder · Teams message · Meeting notes · To-do list · Job request note · Polish my words | Dictate · Cat story · Continue a story · Adoption profile · Social post · Thank-you note · Email · Fix my writing |
| Extras | ERS word list (ReporterBase, RB9, Zoho Desk...) | Story library in Documents\Whiskers Stories |

```
 mic ─▶ Bark 3.0 (GPU if usable, else CPU) ─▶ clean-up ─▶ mode ─▶ type into app / copy / window / story library
                                               fillers        local writing assistant (Ollama)
                                               "comma", "new   ─ or a template if it isn't installed
                                               paragraph"
                                               "scratch that"
                                               word list
```

## Hardware: adapts, never requires a GPU or NPU
* **Installer** checks RAM and NVIDIA CUDA (nvidia-smi), shows what it found, and pre-ticks the right model:
  RTX 30-series+ → Bark Pro on GPU · other NVIDIA → Clean on GPU · no GPU, 12 GB+ → Clean on CPU · otherwise → Bark 3.0 on CPU.
* CPU-only PCs get the ~200 MB CPU build of PyTorch, not the ~2.5 GB CUDA build. "Use the processor only" forces this.
* **App** loads on the GPU when it works and silently falls back to the CPU if loading fails; long audio is chunked so memory stays flat; CPU threads leave headroom so the PC stays responsive.
* NPUs (Intel AI Boost, AMD Ryzen AI) are detected and reported, but Bark has no Windows NPU runtime yet, so they aren't used.
* Writing assistant model by RAM: 16 GB+ → `llama3.2:3b`, 8 GB+ → `llama3.2:1b`, less → templates only.

## Build the installers
Push a tag `v1.0.0` (or run the workflow manually). GitHub Actions on Windows runs the tests, bundles `uv.exe`, and builds
`dist/ERS-Dictate-Setup.exe` and `dist/Whiskers-Setup.exe` with Inno Setup.

Locally on Windows: put `uv.exe` in `installer\`, then `iscc /DProfile=ers installer\setup.iss`.

## Install flow: all inside the wizard, no console windows, no admin rights
1. **Welcome** and **Licence** (Bark CC BY-NC terms).
2. **Your PC** shows the processor, memory, graphics card, NVIDIA CUDA and NPU it found, plus the recommended model and why.
3. **Speech models**: tick one or more Bark models (the recommended one is pre-ticked) and choose "Automatic" or "Processor only".
   A running total shows the download size.
4. **Writing assistant**: optional Ollama + Llama 3.2 sized to the PC's memory (greyed out under 8 GB).
5. **Options** (desktop shortcut, start with Windows), then **Ready** with a summary.
6. **Downloading**: Inno's built-in progress bars for each model and Ollama.
7. **Setting up**: a progress bar while Python 3.11, the GPU or CPU build of PyTorch, app packages and the writing model are set up in the background.
8. **Finish**: start the app, or a list of anything that needs another try.

Inside the app, **⬇ Models** adds, repairs or removes Bark models and the writing model with progress bars. It opens by itself on
first start if no model is installed.

## Customising modes
Each app's modes live in `app/profiles/ers.json` and `app/profiles/whiskers.json`: name, icon, hint, where the result goes
(`paste`, `copy`, `window`, `save`), the instructions for the writing assistant, and a fallback template. Add or edit modes there;
no code changes needed.

## Licence
Bark 3.0 weights are **CC BY-NC 4.0** (non-commercial; commercial licences: license@conway.tech). ERS Dictate is set up for internal
office tasks only, not billed client work. The installer shows these terms before installing.

## Develop
```
uv venv --python 3.11 env && uv pip install --python env torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu
uv pip install --python env -r requirements.txt
env\Scripts\python -m app.main --profile whiskers      # runs in demo mode until a Bark model is in %LOCALAPPDATA%\Whiskers\models\<variant>
python -m pytest tests
```
