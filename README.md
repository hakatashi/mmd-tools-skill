# MMD Tools skill

An agent skill for working with MikuMikuDance models and motions in Blender through [MMD Tools](https://github.com/MMD-Blender/blender_mmd_tools) and [MMD Tools Append](https://github.com/MMD-Blender/blender_mmd_tools_append).

It covers import and export (PMX, PMD, VMD, VPD), posing and expressions, motions and cameras, rigid-body and cloth physics, converting other characters to PMX, Rigify, materials and rendering, and troubleshooting. Most of it was checked by running it, not only by reading documentation.

## Contents

```
skills/mmd-tools/
├── SKILL.md            entry point: workflow, model structure, rules
├── references/         one file per task, plus generated operator and property lists
└── scripts/
    ├── mmdlib.py       helper library that selects, orders and verifies operator calls
    ├── mmd_inspect.py  report on a model and its problems, as JSON
    ├── mmd_render.py   stills from a model, motion, pose, camera and physics
    ├── mmd_export.py   export a PMX and verify the file
    └── dump_api.py     regenerate the operator and property lists
tests/test_skill.py     checks the skill's claims in Blender
AGENTS.md               guidance for agents that work on this repository
```

## Install

Requirements: Blender 4.2 or later with MMD Tools. MMD Tools Append is optional but needed for Rigify, cloth and material presets.

Claude Code, as a plugin:

```
/plugin marketplace add hakatashi/mmd-tools-skill
/plugin install mmd-tools@mmd-tools-skill
```

Or copy `skills/mmd-tools` into `~/.claude/skills/`, or your agent's skill folder.

## Use without an agent

```bash
blender -b --factory-startup --python skills/mmd-tools/scripts/mmd_inspect.py -- model.pmx
blender -b --factory-startup --python skills/mmd-tools/scripts/mmd_render.py -- model.pmx --out shots --motion dance.vmd --physics --frames 1,300 --look mmd
```

## Test

```bash
git clone https://github.com/MMD-Blender/blender_mmd_tools
blender -b --factory-startup --python-exit-code 1 --python tests/test_skill.py -- blender_mmd_tools/samples
```

Several tests assert that a known bug or trap still exists. When one of those fails after an add-on update, the add-on was fixed and the documentation needs updating. After an update, also regenerate the lists:

```bash
blender -b --factory-startup --python skills/mmd-tools/scripts/dump_api.py -- skills/mmd-tools/references
```

## Versions

Written for MMD Tools 4.5.14 and MMD Tools Append 4.5.14. Tested on Blender 4.4.3. Notes on Blender 5.x come from the source code and have not been run.

No models or motions are included. MMD assets have their own terms; check the readme that came with yours.

## License

Copyright 2026 hakatashi. Licensed under the [Apache License 2.0](LICENSE).

Exception: `operators-mmd-tools.md`, `operators-append.md` and `properties.md` in `skills/mmd-tools/references/` are generated from MMD Tools and MMD Tools Append. The operator and property descriptions in them are quoted from those add-ons, which are licensed under GPL-3.0-or-later, and remain under that license.
