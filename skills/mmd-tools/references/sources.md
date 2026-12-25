# Sources and confidence

## How claims were established

- **Tested**: run on Blender 4.4.3 with MMD Tools 4.5.14 and Append 4.5.14, using the sample Miku and Luka models from the MMD Tools repository. `tests/test_skill.py` repeats most of it: rotation axes, IK toggles, round trips, morph binding, export poses, physics baking, cloth conversion traps, pyramid cloth, Rigify integration, head separation, cameras, material conversion, the four render looks. Motion, physics, cloth, Rigify and the looks were also run on a full production character (137,000 vertices, 310 bones, 46 materials, 209 rigid bodies).
- **Read from source**: option semantics, file-format limits, Blender 5.x differences. Not run on Blender 5.x.
- **Community knowledge**: tuning values, animator workflow, MMDBridge advice, AutoLuminous convention. Treat numbers as starting points.

Where old and new advice conflict, the text says so. The main case is rigid-body substeps: the wiki says 1, the current code sets 6.

## Source code

- [MMD-Blender/blender_mmd_tools](https://github.com/MMD-Blender/blender_mmd_tools), commit `6ec6f0e` (4.5.14)
- [MMD-Blender/blender_mmd_tools_append](https://github.com/MMD-Blender/blender_mmd_tools_append), commit `29ef7fa` (4.5.14)

## Documentation and discussions

- [MMD & Blender Wiki](https://mmd-blender.fandom.com/wiki/MMD_Tools/Manual): manual, "Why is physics broken?", "Best Practices", "Unit system", EEVEE benchmark
- [powroupi's wiki](https://github.com/powroupi/blender_mmd_tools/wiki/Documentation): original manual, morph tutorial, PMX error reference, BVH to VMD
- [Append wiki](https://github.com/MMD-Blender/blender_mmd_tools_append/wiki)
- MMD Tools issues: [50](https://github.com/MMD-Blender/blender_mmd_tools/issues/50), [54](https://github.com/MMD-Blender/blender_mmd_tools/issues/54), [129](https://github.com/MMD-Blender/blender_mmd_tools/issues/129), [232](https://github.com/MMD-Blender/blender_mmd_tools/issues/232), [333](https://github.com/MMD-Blender/blender_mmd_tools/issues/333) (physics); [209](https://github.com/MMD-Blender/blender_mmd_tools/issues/209) (morph import); [224](https://github.com/MMD-Blender/blender_mmd_tools/issues/224), [269](https://github.com/MMD-Blender/blender_mmd_tools/issues/269), [286](https://github.com/MMD-Blender/blender_mmd_tools/issues/286) (normals); [289](https://github.com/MMD-Blender/blender_mmd_tools/issues/289) (material morphs); [310](https://github.com/MMD-Blender/blender_mmd_tools/issues/310) (mirroring)
- Append issues: [96](https://github.com/MMD-Blender/blender_mmd_tools_append/issues/96), [103](https://github.com/MMD-Blender/blender_mmd_tools_append/issues/103), [154](https://github.com/MMD-Blender/blender_mmd_tools_append/issues/154), [158](https://github.com/MMD-Blender/blender_mmd_tools_append/issues/158), [179](https://github.com/MMD-Blender/blender_mmd_tools_append/issues/179), [187](https://github.com/MMD-Blender/blender_mmd_tools_append/issues/187) (Rigify)
- [pingpongfrog](https://pingpongfrog.com/archives/1653): T-pose to A-pose. [gogo_rabbit555](https://note.com/gogo_rabbit555/n/n2f016e68986b): MMD to FBX. [soltoluna](https://note.com/soltoluna/n/n735315cf4c9f): Rigify toes. [mmd_physics](https://github.com/killinux/mmd_physics): joint behaviour and unit conversion

## Related tools

[MMDBridge](https://github.com/rintrint/mmdbridge) (bake in MMD), [MikuMikuRig](https://github.com/XiaoFFGel/MikuMikuRig) (Rigify and Mixamo), [MikuMikuPhysics](https://github.com/chris0214/MikuMikuPhysics) (external Bullet, Windows). Mentioned by the maintainers; not evaluated here.
