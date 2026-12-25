# AGENTS.md

Guidance for coding agents that work **on this repository**. To *use* the skill on an MMD model, read [skills/mmd-tools/SKILL.md](skills/mmd-tools/SKILL.md) instead.

## What this is

An agent skill that teaches how to drive MMD Tools and MMD Tools Append in Blender from Python. The product is the documentation and the helper scripts under `skills/mmd-tools/`. There is no build step and no dependency outside Blender.

| Path | Role |
|---|---|
| `skills/mmd-tools/SKILL.md` | Entry point, loaded whenever the skill is used. Keep it near 100 lines |
| `skills/mmd-tools/references/*.md` | One file per task, loaded on demand |
| `skills/mmd-tools/references/operators-*.md`, `properties.md` | **Generated.** Never edit by hand; run `dump_api.py` |
| `skills/mmd-tools/scripts/mmdlib.py` | Helper library. The other scripts are thin command-line wrappers around it |
| `tests/test_skill.py` | Runs the documentation's claims in a real Blender |
| `.claude-plugin/` | Plugin and marketplace manifests |

`skills/mmd-tools/` must work when copied alone into a skill folder. Nothing in it may depend on files outside it.

## Test

The tests need Blender with both add-ons installed, and the `samples` folder of the MMD Tools repository:

```bash
git clone https://github.com/MMD-Blender/blender_mmd_tools
blender -b --factory-startup --python-exit-code 1 --python tests/test_skill.py -- blender_mmd_tools/samples            # all
blender -b --factory-startup --python-exit-code 1 --python tests/test_skill.py -- blender_mmd_tools/samples morphs looks   # some
```

- Test names are the function names without `test_`. Each test starts from an empty scene, so they can run in separate processes.
- Give every parallel Blender process its own copy of the profile through `BLENDER_USER_RESOURCES`. Processes that share one race on the extension cache and fail with "not installed".
- Use a copied profile for experiments too, so the user's own Blender settings stay untouched.
- After changing `mmdlib.py`, run the whole suite. After changing one of the command-line scripts, also run that script on a model; the suite does not cover them.
- Look at the rendered image after any change to materials, lights or cameras. The render tests only catch blank and burnt-out frames.
- Tracebacks about `assets.json` and `ContentCache.__del__` come from Append in background mode and are harmless.

Some tests assert that an upstream **bug still exists**. If one fails after an add-on update, the bug was probably fixed: remove the workaround and the matching text rather than adjusting the assertion.

## Writing rules

- **Do not document what you have not checked.** Run it, or read it in the add-on's source. Mark anything not run, such as Blender 5.x behaviour, as such. `references/sources.md` explains the confidence levels.
- State the version when a claim depends on it. The current baseline is MMD Tools 4.5.14, Append 4.5.14 and Blender 4.4.3.
- Many operators return `FINISHED` after doing nothing. Verify the effect (positions, counts, a re-read file, an image), never the return value.
- When something fails silently, make the helper in `mmdlib.py` raise `MMDError` and add the symptom to `references/troubleshooting.md`.
- Every `mmd.<name>` in the documentation must exist in `mmdlib.py`, and every relative link must resolve.
- Write in English: short, direct sentences, with Japanese bone and morph names as they appear in models.
- Put a fact in one place and link to it. Do not copy text from wikis or issues; summarise and add the link to `sources.md`.

## Code rules

- Python 3.11, standard library plus what Blender bundles.
- Find the add-ons with `mmdlib.addon_module()` or `mmdlib.core()`. Their module path depends on the extension repository.
- Select through `mmd.select()` before calling an operator; most depend on the selection and the active object.
- Address bones and morphs by their Japanese MMD name, and rotate in model space with `mmd.rotate()`.
- Name nodes and objects the library creates (`mmdlib_*`, `MMD Preview *`) so that they can be found and removed again.
- Comments explain why, usually which add-on behaviour makes the line necessary.

## Updating for a new add-on version

1. Run the test suite and handle the failures as described above.
2. Regenerate the lists and read the diff for new, renamed and removed operators:
   `blender -b --factory-startup --python skills/mmd-tools/scripts/dump_api.py -- skills/mmd-tools/references`
3. Update the version numbers in `SKILL.md`, `README.md`, this file and `references/sources.md`, and `version` in `.claude-plugin/plugin.json`.

## License

The repository is Apache-2.0. The generated reference files quote descriptions from the add-ons, which are GPL-3.0-or-later; `README.md` and the header of each file say so. Do not copy add-on code or text anywhere else.

## Do not commit

- MMD models, motions, poses or textures, or renders of them. Their terms usually forbid redistribution.
- Names or paths from anyone's machine. Use neutral examples such as `C:/models/miku/miku.pmx`.
- `__pycache__`, `.blend` files and test output.
