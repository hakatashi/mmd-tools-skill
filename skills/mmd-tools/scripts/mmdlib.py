"""Helpers for driving MMD Tools and MMD Tools Append from Python.

Import it from a headless script, or paste/exec it through a live Blender bridge:

    import sys; sys.path.insert(0, "<skill>/scripts")
    import mmdlib as mmd

Every function works on the *root* object of a model (the EMPTY whose
``mmd_type`` is ``"ROOT"``) or on any object belonging to the model.
Bones and morphs are addressed by their Japanese MMD names.
"""

import importlib
import logging
import math
import os
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector

MMD_SCALE = 0.08  # 1 MMD unit = 8 cm
_CANDIDATE_REPOS = ("blender_org", "user_default", "vscode_development")


class MMDError(RuntimeError):
    """Raised when an MMD Tools operation did not do what was asked."""


# --------------------------------------------------------------------------
# Add-ons
# --------------------------------------------------------------------------


def addon_module(name="mmd_tools"):
    """Return the imported add-on package, enabling it when it is installed."""
    import addon_utils

    for key in sorted(sys.modules):
        if key == name or key.endswith("." + name):
            if hasattr(bpy.types, "Object") and _is_enabled(key):
                return sys.modules[key]

    installed = [m.__name__ for m in addon_utils.modules() if m.__name__.split(".")[-1] == name]
    preferred = [f"bl_ext.{repo}.{name}" for repo in _CANDIDATE_REPOS]
    installed.sort(key=lambda m: preferred.index(m) if m in preferred else len(preferred))
    for module_name in installed:
        if addon_utils.enable(module_name, default_set=True):
            return importlib.import_module(module_name)
    raise MMDError(f"Add-on '{name}' is not installed. Install it from Preferences > Get Extensions.")


def _is_enabled(module_name):
    return module_name in bpy.context.preferences.addons


def ensure_addons(append=False, rigify=False):
    """Enable the add-ons. Returns {name: version}."""
    import addon_utils

    if rigify:
        addon_utils.enable("rigify", default_set=True)
    versions = {}
    for name in ["mmd_tools"] + (["mmd_tools_append"] if append else []):
        module = addon_module(name)
        versions[name] = _manifest_version(module)
    logging.getLogger().setLevel(logging.WARNING)
    repair_drivers()
    return versions


def repair_drivers():
    """Revive drivers that were loaded before MMD Tools was enabled. Returns the count.

    `blender -b --factory-startup scene.blend --python x.py` reads the file first, so
    drivers on mmd_root properties (group, bone and material morphs) are flagged
    invalid and stay dead after the add-on is enabled. Rewriting them clears the flag.
    """
    count = 0
    for collection in (bpy.data.objects, bpy.data.shape_keys, bpy.data.materials, bpy.data.node_groups):
        for block in collection:
            for owner in (block, getattr(block, "node_tree", None)):
                for curve in owner.animation_data.drivers if owner and owner.animation_data else ():
                    if not curve.driver.is_valid:
                        curve.driver.expression = curve.driver.expression
                        count += 1
    return count


def _manifest_version(module):
    import tomllib

    path = os.path.join(os.path.dirname(module.__file__), "blender_manifest.toml")
    if not os.path.exists(path):
        return "legacy add-on"
    with open(path, "rb") as f:
        return tomllib.load(f)["version"]


def core(submodule):
    """Import a submodule, e.g. core('core.pmx') for the PMX parser."""
    return importlib.import_module(addon_module("mmd_tools").__name__ + "." + submodule)


# --------------------------------------------------------------------------
# Model structure and selection
# --------------------------------------------------------------------------


def find_root(obj):
    while obj is not None and obj.mmd_type != "ROOT":
        obj = obj.parent
    return obj


def models():
    """All model roots in the current scene."""
    return [o for o in bpy.context.scene.objects if o.mmd_type == "ROOT"]


def root_of(obj=None):
    if obj is None:
        obj = bpy.context.view_layer.objects.active
        if find_root(obj) is None:
            roots = models()
            if len(roots) == 1:
                return roots[0]
            raise MMDError(f"Select a model first; scene has {len(roots)} MMD models")
    root = find_root(obj)
    if root is None:
        raise MMDError(f"'{obj.name}' is not part of an MMD model")
    return root


def armature(obj=None):
    for child in root_of(obj).children:
        if child.type == "ARMATURE":
            return child
    raise MMDError("Model has no armature")


def meshes(obj=None):
    return [o for o in armature(obj).children_recursive if o.type == "MESH" and o.mmd_type == "NONE"]


def _descendants(obj, mmd_type):
    return sorted((o for o in root_of(obj).children_recursive if o.mmd_type == mmd_type), key=lambda o: o.name)


def rigid_bodies(obj=None):
    return _descendants(obj, "RIGID_BODY")


def joints(obj=None):
    return _descendants(obj, "JOINT")


def placeholder(obj=None):
    """The '.placeholder' mesh holding the morph sliders, or None before binding."""
    return next((o for o in root_of(obj).children if o.mmd_type == "PLACEHOLDER" and o.type == "MESH"), None)


def select(active, *others):
    """Leave any edit/pose mode, then select exactly these objects."""
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for o in list(bpy.context.view_layer.objects.selected):
        o.select_set(False)
    for o in (active, *others):
        o.hide_select = False
        if o.hide_get():
            o.hide_set(False)
        o.select_set(True)
        if not o.select_get():
            raise MMDError(f"Could not select '{o.name}': it is hidden by a collection or a parent setting")
    bpy.context.view_layer.objects.active = active


def pose_mode(obj=None, bones=()):
    """Enter pose mode with the given bones selected (names or PoseBones)."""
    arm = armature(obj)
    select(arm)
    bpy.ops.object.mode_set(mode="POSE")
    names = {b if isinstance(b, str) else b.name for b in bones}
    for pb in arm.pose.bones:
        _set_bone_select(pb, pb.name in names)
    if names:
        arm.data.bones.active = arm.data.bones[next(iter(names))]
    return arm


def _set_bone_select(pose_bone, state):
    # Blender 5.0 moved selection from Bone to PoseBone.
    if bpy.app.version >= (5, 0):
        pose_bone.select = state
    else:
        pose_bone.bone.select = state


# --------------------------------------------------------------------------
# Import
# --------------------------------------------------------------------------


def import_model(path, scale=MMD_SCALE, **options):
    """Import a .pmx/.pmd and return its root. Raises when nothing was created."""
    if not os.path.isfile(path):
        raise MMDError(f"No such file: {path}")
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    before = set(models())
    options.setdefault("log_level", "WARNING")
    bpy.ops.mmd_tools.import_model(filepath=os.path.abspath(path), scale=scale, **options)
    new = [r for r in models() if r not in before]
    if not new:
        raise MMDError(f"Import produced no model: {path}")
    return new[0]


def import_motion(path, target=None, start=None, margin=0, new_action=True, scale=MMD_SCALE, **options):
    """Import a .vmd onto a model root, armature, mesh, camera or light.

    ``start`` is the Blender frame that VMD frame 0 (after the margin) lands on.
    ``new_action=False`` merges the keys into whatever action already exists.
    """
    if not os.path.isfile(path):
        raise MMDError(f"No such file: {path}")
    target = target or root_of()
    select(target)
    scene = bpy.context.scene
    if start is not None:
        scene.frame_set(start)
    if margin and scene.frame_current not in (0, 1):
        raise MMDError("MMD Tools ignores 'margin' unless the current frame is 0 or 1")
    options.setdefault("log_level", "WARNING")
    bpy.ops.mmd_tools.import_vmd(filepath=os.path.abspath(path), scale=scale, margin=margin, create_new_action=new_action, **options)
    return scene.frame_start, scene.frame_end


def import_pose(path, target=None, scale=MMD_SCALE, **options):
    """Apply a .vpd at the current frame. It is keyed, and a pose marker is added."""
    if not os.path.isfile(path):
        raise MMDError(f"No such file: {path}")
    select(target or root_of())
    directory, name = os.path.split(os.path.abspath(path))
    # The operator reads only 'files' + 'directory'; 'filepath' alone is a silent no-op.
    bpy.ops.mmd_tools.import_vpd(files=[{"name": name}], directory=directory, scale=scale, **options)


# --------------------------------------------------------------------------
# Bones and posing
# --------------------------------------------------------------------------

_WIDTH = str.maketrans("０１２３４５６７８９ＩＫＤＰＣ", "0123456789IKDPC")


def _norm(name):
    return name.translate(_WIDTH)


def bone_map(obj=None):
    """{Japanese MMD name: PoseBone}, ignoring helper bones."""
    result = {}
    for pb in armature(obj).pose.bones:
        if not pb.is_mmd_shadow_bone:
            result[pb.mmd_bone.name_j or pb.name] = pb
    return result


def bone(name, obj=None):
    """Find a pose bone by Japanese name; full/half-width digits and letters are equivalent."""
    bones = bone_map(obj)
    if name in bones:
        return bones[name]
    for key, pb in bones.items():
        if _norm(key) == _norm(name):
            return pb
    pb = armature(obj).pose.bones.get(name)
    if pb is None:
        raise MMDError(f"No bone '{name}'")
    return pb


def rotate(name, axis, degrees, obj=None, add=False):
    """Rotate a bone about an armature-space axis ('X', 'Y', 'Z' or a vector).

    The model faces -Y, +Z is up and its left side is +X. Bone-local axes differ
    from model to model, so poses written this way are portable.
    """
    pb = bone(name, obj)
    axis = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}.get(axis, axis)
    rest = pb.bone.matrix_local.to_3x3()
    world = Matrix.Rotation(math.radians(degrees), 3, Vector(axis))
    local = (rest.inverted() @ world @ rest).to_quaternion()
    current = pb.matrix_basis.to_quaternion() if add else Quaternion()
    _set_rotation(pb, local @ current)
    return pb


def _set_rotation(pb, quaternion):
    if pb.rotation_mode == "QUATERNION":
        pb.rotation_quaternion = quaternion
    elif pb.rotation_mode == "AXIS_ANGLE":
        axis, angle = quaternion.to_axis_angle()
        pb.rotation_axis_angle = (angle, *axis)
    else:
        pb.rotation_euler = quaternion.to_euler(pb.rotation_mode)


def move(name, offset, obj=None, add=False):
    """Offset a bone from its rest position by an armature-space vector (Blender units)."""
    pb = bone(name, obj)
    if all(pb.lock_location):
        raise MMDError(f"'{name}' is rotation-only in this model; its location is locked")
    local = pb.bone.matrix_local.to_3x3().inverted() @ Vector(offset)
    pb.location = pb.location + local if add else local
    return pb


def set_ik(name, enabled, obj=None):
    """Toggle an IK control bone, e.g. set_ik('左足ＩＫ', False)."""
    bone(name, obj).mmd_ik_toggle = enabled


def key_pose(frame, obj=None, only_moved=True):
    """Insert location/rotation keys on every (moved) bone at ``frame``."""
    count = 0
    for pb in bone_map(obj).values():
        if only_moved and pb.matrix_basis == Matrix.Identity(4):
            continue
        path = {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(pb.rotation_mode, "rotation_euler")
        pb.keyframe_insert(path, frame=frame)
        if not all(pb.lock_location):
            pb.keyframe_insert("location", frame=frame)
        count += 1
    return count


def reset_pose(obj=None):
    for pb in armature(obj).pose.bones:
        pb.matrix_basis.identity()


def head_position(name, obj=None):
    """World position of a bone head after IK, constraints and physics."""
    arm = armature(obj)
    bpy.context.view_layer.update()
    evaluated = arm.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return arm.matrix_world @ evaluated.pose.bones[bone(name, obj).name].head


def apply_pose_as_rest(obj=None):
    """Make the current pose the rest pose and keep every shape key.

    Use it to turn a T-pose rig into MMD's A-pose. Blender refuses to apply an
    Armature modifier on a mesh with shape keys, so each key is deformed on its own.
    """
    import numpy as np

    root = root_of(obj)
    if root.mmd_root.is_built:
        raise MMDError("Clean the physics first (mmd_tools.clean_rig)")
    if placeholder(root) and not placeholder(root).data.shape_keys.key_blocks[0].mute:
        raise MMDError("Unbind the morph sliders first (morph_slider_setup type='UNBIND')")
    if rigid_bodies(root):
        logging.warning("Rigid bodies and joints are not moved; rebuild or reposition the ones on posed bones")

    def coordinates(mesh_object):
        bpy.context.view_layer.update()
        evaluated = mesh_object.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        data = np.empty(len(mesh.vertices) * 3, np.float32)
        mesh.vertices.foreach_get("co", data)
        evaluated.to_mesh_clear()
        return data

    for ob in meshes(root):
        others = [(m, m.show_viewport) for m in ob.modifiers if m.type != "ARMATURE"]
        for m, _ in others:
            m.show_viewport = False
        keys = ob.data.shape_keys.key_blocks if ob.data.shape_keys else None
        if keys:
            state = ob.show_only_shape_key, ob.active_shape_key_index, [k.mute for k in keys]
            ob.show_only_shape_key = True
            deformed = []
            for i, key in enumerate(keys):
                key.mute = False
                ob.active_shape_key_index = i
                deformed.append(coordinates(ob))
            for key, data, mute in zip(keys, deformed, state[2]):
                key.data.foreach_set("co", data)
                key.mute = mute
            ob.data.vertices.foreach_set("co", deformed[0])
            ob.show_only_shape_key, ob.active_shape_key_index = state[0], state[1]
        else:
            ob.data.vertices.foreach_set("co", coordinates(ob))
        for m, show in others:
            m.show_viewport = show
        ob.data.update()

    pose_mode(root)
    bpy.ops.pose.armature_apply(selected=False)
    bpy.ops.object.mode_set(mode="OBJECT")


# --------------------------------------------------------------------------
# Morphs
# --------------------------------------------------------------------------

MORPH_TYPES = ("vertex_morphs", "group_morphs", "bone_morphs", "material_morphs", "uv_morphs")


def morph_names(obj=None):
    r = root_of(obj).mmd_root
    return {t: [m.name for m in getattr(r, t)] for t in MORPH_TYPES}


def bind_morphs(obj=None):
    """Create the slider mesh so group, bone, UV and material morphs work."""
    select(root_of(obj))
    bpy.ops.mmd_tools.morph_slider_setup(type="BIND")
    return placeholder(obj)


def unbind_morphs(obj=None):
    select(root_of(obj))
    bpy.ops.mmd_tools.morph_slider_setup(type="UNBIND")


def set_morph(name, value, obj=None, frame=None):
    """Set a morph and optionally key it.

    When the sliders are bound the mesh shape keys are driven, so the value has to
    go to the placeholder. When they are not bound only vertex morphs can be set.
    """
    ph = placeholder(obj)
    if ph and not ph.data.shape_keys.key_blocks[0].mute:
        owners = [ph]
    else:
        owners = [m for m in meshes(obj) if m.data.shape_keys]
    hit = 0
    for owner in owners:
        key = owner.data.shape_keys.key_blocks.get(name)
        if key is None:
            continue
        key.value = value
        if frame is not None:
            key.keyframe_insert("value", frame=frame)
        hit += 1
    if not hit:
        known = any(name in names for names in morph_names(obj).values())
        raise MMDError(f"Morph '{name}' needs bind_morphs() first" if known else f"No morph '{name}'")


# --------------------------------------------------------------------------
# Physics
# --------------------------------------------------------------------------


def build_physics(obj=None, start=None, end=None, substeps=6, iterations=10, bake=True, non_collision_distance_scale=1.5):
    """Build the rigid-body rig and bake it. Returns the baked frame range."""
    root = root_of(obj)
    scene = bpy.context.scene
    if not rigid_bodies(root):
        raise MMDError("Model has no rigid bodies")
    start = scene.frame_start if start is None else start
    end = scene.frame_end if end is None else end
    free_physics_bake()
    if scene.rigidbody_world is None:
        bpy.ops.rigidbody.world_add()
    cache = scene.rigidbody_world.point_cache
    cache.frame_start, cache.frame_end = start, end
    scene.frame_set(start)
    select(root)
    bpy.ops.mmd_tools.build_rig(non_collision_distance_scale=non_collision_distance_scale)
    bpy.ops.mmd_tools.rigid_body_world_update()  # also resets substeps/iterations to 6/10
    world = scene.rigidbody_world
    world.enabled = True
    world.substeps_per_frame, world.solver_iterations = substeps, iterations
    world.point_cache.frame_start, world.point_cache.frame_end = start, end
    if bake:
        bake_point_cache(world.point_cache)
    scene.frame_set(start)
    return start, end


def add_physics_chains(columns, anchor, obj=None, ring=False, group=2, no_collide=(), radius=0.15, mass=1.0, mass_falloff=0.8, damping=0.5, swing=20.0, ring_swing=10.0):
    """Give bone chains (hair strands, skirt columns) rigid bodies and joints.

    columns: list of chains, each a list of Japanese bone names from root to tip.
    anchor:  bone the chains hang from; it gets a bone-driven body if it has none.
    ring:    also join neighbouring columns row by row, closing the loop. Skirts need
             it, and Append's surface cloth conversion only works on such a grid.
    group / no_collide: PMX collision group (0-15) and the groups it ignores.
    Returns (bodies, joints) created.
    """
    root = root_of(obj)
    before_bodies, before_joints = set(rigid_bodies(root)), set(joints(root))
    scene = bpy.context.scene
    if scene.rigidbody_world is None:
        bpy.ops.rigidbody.world_add()
    # Bodies added on any other frame jump to the world origin.
    scene.frame_set(scene.rigidbody_world.point_cache.frame_start)
    mask = [i in set(no_collide) | {group} for i in range(16)]

    def add(bone_name, kind, **settings):
        pb = bone(bone_name, root)
        old = set(rigid_bodies(root))
        pose_mode(root, [pb])
        bpy.ops.mmd_tools.rigid_body_add(rigid_type=kind, rigid_shape="CAPSULE", linear_damping=damping, angular_damping=damping, **settings)
        return next(b for b in rigid_bodies(root) if b not in old)

    def join(first, second, degrees):
        limit = math.radians(degrees)
        select(first, second)
        bpy.ops.mmd_tools.joint_add(limit_angular_lower=(-limit,) * 3, limit_angular_upper=(limit,) * 3)

    anchor_name = bone(anchor, root).name
    anchor_body = next((b for b in rigid_bodies(root) if b.mmd_rigid.bone == anchor_name and b.mmd_rigid.type == "0"), None)
    if anchor_body is None:
        anchor_body = add(anchor, "0", size=(0.3, 0.5, 0), collision_group_number=0)

    grid = []
    for chain in columns:
        bodies = []
        for i, name in enumerate(chain):
            bodies.append(add(name, "1", size=(radius, max(0.05, 1 - 2 * radius), 0), mass=mass * mass_falloff**i, collision_group_number=group, collision_group_mask=mask))
        for first, second in zip([anchor_body] + bodies, bodies):
            join(first, second, swing)
        grid.append(bodies)
    if ring and len(grid) > 2:
        for left, right in zip(grid, grid[1:] + grid[:1]):
            for first, second in zip(left, right):
                join(first, second, ring_swing)
    select(root)
    return [b for b in rigid_bodies(root) if b not in before_bodies], [j for j in joints(root) if j not in before_joints]


def bake_point_cache(cache, obj=None):
    override = {"scene": bpy.context.scene, "point_cache": cache}
    if obj is not None:
        override.update(object=obj, active_object=obj)
    with bpy.context.temp_override(**override):
        bpy.ops.ptcache.bake(bake=True)
    if not cache.is_baked:
        raise MMDError("Bake did not complete")


def free_physics_bake():
    world = bpy.context.scene.rigidbody_world
    if world and world.point_cache.is_baked:
        with bpy.context.temp_override(scene=bpy.context.scene, point_cache=world.point_cache):
            bpy.ops.ptcache.free_bake()


def clean_physics(obj=None):
    """Remove the temporary physics rig and its bake."""
    free_physics_bake()
    select(root_of(obj))
    bpy.ops.mmd_tools.clean_rig()


def physics_bones(obj=None):
    bones = armature(obj).pose.bones
    names = [r.mmd_rigid.bone for r in rigid_bodies(obj) if r.mmd_rigid.type != "0"]
    return list(dict.fromkeys(n for n in names if n in bones))


def physics_to_keyframes(obj=None, start=None, end=None):
    """Bake simulated bones to keys, then remove the physics rig.

    Cleaning the rig re-enables IK on physics bones and reconnects them, which
    would override the baked keys, so both are switched off afterwards.
    """
    root = root_of(obj)
    scene = bpy.context.scene
    if not root.mmd_root.is_built:
        raise MMDError("Call build_physics() first")
    start = scene.frame_start if start is None else start
    end = scene.frame_end if end is None else end
    names = physics_bones(root)
    arm = pose_mode(root, names)
    bpy.ops.nla.bake(frame_start=start, frame_end=end, only_selected=True, visual_keying=True, clear_constraints=False, use_current_action=True, bake_types={"POSE"})
    bpy.ops.object.mode_set(mode="OBJECT")
    clean_physics(root)
    for name in names:
        for c in arm.pose.bones[name].constraints:
            if c.type == "IK":
                c.mute = True
    select(arm)
    bpy.ops.object.mode_set(mode="EDIT")
    for name in names:
        arm.data.edit_bones[name].use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    return names


def set_cloth_subdivision(cloth_object, level):
    """Change the subdivision of an Append physics cloth and rebind everything.

    Replaces the 'Subdivision Levels' property, whose setter calls operators in a
    way Blender 4.0+ rejects and leaves the bindings stale.
    """
    subsurf = cloth_object.modifiers["physics_cloth_subsurface"]
    smooth = cloth_object.modifiers.get("physics_cloth_smooth")
    followers = [(o, m) for o in bpy.data.objects for m in o.modifiers if m.type == "SURFACE_DEFORM" and m.target == cloth_object]

    def toggle(owner, operator, modifier):
        with bpy.context.temp_override(object=owner, active_object=owner):
            operator(modifier=modifier.name)

    for owner, m in followers:
        if m.is_bound:
            toggle(owner, bpy.ops.object.surfacedeform_bind, m)
    subsurf.levels = subsurf.render_levels = level
    if smooth:
        smooth.show_viewport = smooth.show_render = level > 0
        if level > 0:
            if smooth.is_bind:
                toggle(cloth_object, bpy.ops.object.correctivesmooth_bind, smooth)
            toggle(cloth_object, bpy.ops.object.correctivesmooth_bind, smooth)
    bpy.context.view_layer.update()
    for owner, m in followers:
        toggle(owner, bpy.ops.object.surfacedeform_bind, m)
        if not m.is_bound:
            raise MMDError(f"Surface Deform on '{owner.name}' failed to bind")


# --------------------------------------------------------------------------
# Validation and export
# --------------------------------------------------------------------------


def validate(obj=None):
    """Return a list of problems that would hurt a PMX/VMD in MMD itself."""
    root = root_of(obj)
    arm = armature(root)
    problems = []

    def check_name(kind, name, limit=15):
        try:
            size = len(name.encode("cp932"))
        except UnicodeEncodeError:
            problems.append(f"{kind} '{name}' has characters outside cp932")
            return
        if limit and size > limit:
            problems.append(f"{kind} '{name}' is {size} bytes in cp932; VMD stores {limit}")

    check_name("Model name", root.mmd_root.name, limit=20)
    if not root.mmd_root.name:
        problems.append("Model name is empty")

    seen = set()
    for pb in arm.pose.bones:
        if pb.is_mmd_shadow_bone:
            continue
        name = pb.mmd_bone.name_j or pb.name
        if name in seen:
            problems.append(f"Duplicate bone name '{name}'")
        seen.add(name)
        check_name("Bone", name)

    seen = set()
    for names in morph_names(root).values():
        for name in names:
            if name in seen:
                problems.append(f"Duplicate morph name '{name}'")
            seen.add(name)
            check_name("Morph", name)

    framed = {(i.type, i.name) for f in root.mmd_root.display_item_frames for i in f.data}
    loose = [n for n in seen if ("MORPH", n) not in framed]
    if loose:
        problems.append(f"{len(loose)} morphs are in no display frame, so MMD will not list them: {loose[:5]}")
    unframed = [pb.name for pb in arm.pose.bones if not pb.is_mmd_shadow_bone and not _bone_hidden(pb) and ("BONE", pb.name) not in framed]
    if unframed:
        problems.append(f"{len(unframed)} visible bones are in no display frame: {unframed[:5]}")

    deform = {pb.name for pb in arm.pose.bones if not pb.is_mmd_shadow_bone}
    for ob in meshes(root):
        groups = {g.index for g in ob.vertex_groups if g.name in deform}
        over = unweighted = 0
        for v in ob.data.vertices:
            n = sum(1 for g in v.groups if g.group in groups and g.weight > 0)
            over += n > 4
            unweighted += n == 0
        if over:
            problems.append(f"'{ob.name}': {over} vertices have more than 4 bone weights; export keeps the 4 largest")
        if unweighted:
            problems.append(f"'{ob.name}': {unweighted} vertices have no bone weight and will follow bone 0")
        for slot in ob.material_slots:
            tree = slot.material and slot.material.node_tree
            for node in tree.nodes if tree else ():
                if node.type == "TEX_IMAGE" and node.image and node.image.filepath:
                    if not node.image.packed_file and not os.path.exists(bpy.path.abspath(node.image.filepath)):
                        problems.append(f"Material '{slot.material.name}': missing texture {node.image.filepath}")

    for r in rigid_bodies(root):
        # Bone-driven bodies need a bone. Free dynamic ones are common as end weights.
        if r.mmd_rigid.type == "0" and r.mmd_rigid.bone not in arm.pose.bones:
            problems.append(f"Bone-driven rigid body '{r.name}' is linked to no bone")
    for j in joints(root):
        c = j.rigid_body_constraint
        if c is None or c.object1 is None or c.object2 is None:
            problems.append(f"Joint '{j.name}' does not connect two rigid bodies")
    return problems


def _bone_hidden(pb):
    return pb.hide if bpy.app.version >= (5, 0) else pb.bone.hide


def pmx_summary(path):
    """Parse a PMX without importing it. Useful to verify an export."""
    model = core("core.pmx").load(path)
    folder = os.path.dirname(os.path.abspath(path))
    return {
        "name": model.name,
        "vertices": len(model.vertices),
        "faces": len(model.faces),
        "materials": [m.name for m in model.materials],
        "bones": [b.name for b in model.bones],
        "morphs": [m.name for m in model.morphs],
        "rigid_bodies": len(model.rigids),
        "joints": len(model.joints),
        "display_frames": {d.name: len(d.data) for d in model.display},
        "missing_textures": [os.path.relpath(str(t.path), folder) for t in model.textures if not os.path.isfile(str(t.path))],
    }


def export_model(path, obj=None, scale=1 / MMD_SCALE, allow_built=False, **options):
    """Export a PMX and read it back. Returns pmx_summary().

    With physics built, MMD Tools exports the current pose and expression as the
    model's base shape, so that is refused unless ``allow_built`` is set.
    """
    if root_of(obj).mmd_root.is_built and not allow_built:
        raise MMDError("Physics is built; call clean_physics() so the model exports in its rest pose")
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    stamp = os.path.getmtime(path) if os.path.exists(path) else None
    select(root_of(obj))
    options.setdefault("log_level", "WARNING")
    bpy.ops.mmd_tools.export_pmx(filepath=path, scale=scale, **options)
    if not os.path.exists(path) or os.path.getmtime(path) == stamp:
        raise MMDError(f"Export did not write {path}")
    return pmx_summary(path)


def export_motion(path, target=None, scale=1 / MMD_SCALE, use_frame_range=True, **options):
    """Export a VMD from a model root, armature, mesh, MMD camera or MMD light."""
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    select(target or root_of())
    bpy.ops.mmd_tools.export_vmd(filepath=path, scale=scale, use_frame_range=use_frame_range, **options)
    motion = core("core.vmd").File()
    motion.load(filepath=path)
    return {
        "bones": {k: len(v) for k, v in (motion.boneAnimation or {}).items()},
        "morphs": {k: len(v) for k, v in (motion.shapeKeyAnimation or {}).items()},
        "camera": len(motion.cameraAnimation or []),
        "light": len(motion.lightAnimation or []),
    }


def export_pose(path, target=None, scale=1 / MMD_SCALE, **options):
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    select(target or root_of())
    bpy.ops.mmd_tools.export_vpd(filepath=path, scale=scale, **options)
    if not os.path.exists(path):
        raise MMDError(f"Export did not write {path}")


# --------------------------------------------------------------------------
# Materials
# --------------------------------------------------------------------------


def materials(obj=None):
    """{name without .001 suffix: material} in slot order."""
    result = {}
    for ob in meshes(obj):
        for slot in ob.material_slots:
            if slot.material:
                name, _, suffix = slot.material.name.rpartition(".")
                result.setdefault(name if suffix.isdigit() and name else slot.material.name, slot.material)
    return result


def material_alpha(obj=None):
    """{material: alpha} as MMD would show it now, material morphs included."""
    root = root_of(obj)
    ph = placeholder(root)
    weights = {}
    if ph and not ph.data.shape_keys.key_blocks[0].mute:
        weights = {k.name: k.value for k in ph.data.shape_keys.key_blocks}
        for group in root.mmd_root.group_morphs:
            for item in group.data:
                if item.morph_type == "material_morphs":
                    weights[item.name] = weights.get(item.name, 0) + weights.get(group.name, 0) * item.factor
    alpha = {s.material: s.material.mmd_material.alpha for m in meshes(root) for s in m.material_slots if s.material}
    for morph in root.mmd_root.material_morphs:
        weight = weights.get(morph.name, 0)
        for offset in morph.data if weight else ():
            targets = [m for m in alpha if not offset.material or m.name == offset.material]
            for m in targets:
                value = offset.diffuse_color[3]
                alpha[m] = alpha[m] * (1 + (value - 1) * weight) if offset.offset_type == "MULT" else alpha[m] + value * weight
    return {m: min(max(a, 0.0), 1.0) for m, a in alpha.items()}


def convert_to_principled(obj=None, ior=1.45, roughness=0.6, subsurface=0.001):
    """convert_materials() that keeps hidden parts hidden. Returns the hidden materials.

    MMD Tools links the texture alpha over the material alpha, so parts with alpha 0
    (spare ears, shoes, blush) appear after conversion. This multiplies the two. The
    current state of material morphs is baked in, since conversion removes them.
    """
    alpha = material_alpha(obj)
    select(*meshes(obj))
    bpy.ops.mmd_tools.convert_materials(use_principled=True, clean_nodes=True, subsurface=subsurface)
    for material, value in alpha.items():
        tree = material.node_tree
        shader = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if shader is None:
            continue
        shader.inputs["IOR"].default_value = ior  # the operator leaves 1.0: no highlights at all
        shader.inputs["Roughness"].default_value = roughness
        socket = shader.inputs["Alpha"]
        if not socket.is_linked:
            socket.default_value = value
        elif value < 1:
            source = socket.links[0].from_socket
            multiply = tree.nodes.new("ShaderNodeMath")
            multiply.name = multiply.label = "mmd_material_alpha"
            multiply.operation = "MULTIPLY"
            multiply.location = shader.location.x - 200, shader.location.y - 300
            multiply.inputs[1].default_value = value
            tree.links.new(source, multiply.inputs[0])
            tree.links.new(multiply.outputs[0], socket)
    return [m for m, value in alpha.items() if value == 0]


def apply_preset(material, preset, **inputs):
    """Apply an Append material preset, then set inputs on the preset's node group.

    apply_preset(mats["肌"], "MATERIAL_SKIN_BUMP", Strength=0.1). Sizes and strengths in
    the presets do not suit every model, so expect to set Scale and Strength.
    """
    owner = next(o for o in bpy.context.scene.objects if o.type == "MESH" and material.name in o.data.materials)
    select(owner)
    owner.active_material_index = owner.data.materials.find(material.name)
    material.mmd_tools_append_material.thumbnails = preset
    groups = [n for n in material.node_tree.nodes if n.type == "GROUP" and not n.name.startswith("mmd_")]
    for name, value in inputs.items():
        sockets = [n.inputs[name] for n in groups if name in n.inputs and not n.inputs[name].is_linked]
        if not sockets:
            known = sorted({i.name for n in groups for i in n.inputs if not i.is_linked})
            raise MMDError(f"{preset} has no input '{name}'; it has {known}")
        for socket in sockets:
            socket.default_value = value


def apply_toon(obj=None, gain=0.75):
    """Append's toon preset on every visible material, corrected for exposure.

    The preset treats the texture as the *shadow* colour and lightens lit areas by about
    1.3, which burns out skin and white cloth. ``gain`` darkens its input to compensate.
    Its shadow test fires below a brightness of 0.1, so use setup_preview(ambient=0.05);
    with a normal world there are no shadows at all.
    """
    changed = []
    for material, alpha in material_alpha(obj).items():
        if alpha == 0:
            continue
        apply_preset(material, "MATERIAL_TOON_SHADER")
        tree = material.node_tree
        socket = tree.nodes["toon_shader_texture"].inputs["Base Color"]
        mix = tree.nodes.get("mmdlib_toon_gain") or tree.nodes.new("ShaderNodeVectorMath")
        mix.name = mix.label = "mmdlib_toon_gain"
        mix.operation = "SCALE"
        mix.inputs["Scale"].default_value = gain
        if socket.links[0].from_node != mix:
            tree.links.new(socket.links[0].from_socket, mix.inputs[0])
            tree.links.new(mix.outputs[0], socket)
        changed.append(material)
    return changed


def set_mmd_shading(light=None, unlit=True):
    """Make every imported MMD material shade as MMD does. Reverse with reset_mmd_shading().

    As imported, the toon ramp follows the camera (surfaces facing slightly down turn to
    the shade colour whatever the light does) and a diffuse shader adds Blender's own
    shading on top. This drives the ramp by the light direction, as MMD does. With
    ``unlit`` it also shows the resulting colour directly, without cast shadows.

    ``light`` is a sun object; without one MMD's default light direction is used. Call it
    again after turning the light. It edits the two node groups all MMD materials share,
    so export is not affected.
    """
    reset_mmd_shading()
    direction = Vector((0.5, -0.5, 1.0))  # MMD's default light (-0.5, -1, 0.5), towards the light
    if light is not None:
        bpy.context.view_layer.update()
        direction = light.matrix_world.to_quaternion() @ Vector((0, 0, 1))
    direction.normalize()

    def node(tree, kind, name, **settings):
        n = tree.nodes.new(kind)
        n.name = n.label = "mmdlib_" + name
        for key, value in settings.items():
            setattr(n, key, value)
        return n

    uv = bpy.data.node_groups.get("MMDTexUV")
    shader = bpy.data.node_groups.get("MMDShaderDev")
    if uv is None or shader is None:
        raise MMDError("No MMD shader in this file; import a model first or restore converted materials")
    output = next(n for n in uv.nodes if n.type == "GROUP_OUTPUT")
    normal = next(n for n in uv.nodes if n.type == "TEX_COORD").outputs["Normal"]
    world = node(uv, "ShaderNodeVectorTransform", "world_normal", vector_type="NORMAL", convert_from="OBJECT", convert_to="WORLD")
    dot = node(uv, "ShaderNodeVectorMath", "n_dot_l", operation="DOT_PRODUCT")
    dot.inputs[1].default_value = direction
    half = node(uv, "ShaderNodeMath", "half", operation="MULTIPLY_ADD")
    half.inputs[1].default_value = half.inputs[2].default_value = 0.5
    combine = node(uv, "ShaderNodeCombineXYZ", "toon_uv")
    combine.inputs["X"].default_value = 0.5
    uv.links.new(normal, world.inputs[0])
    uv.links.new(world.outputs[0], dot.inputs[0])
    uv.links.new(dot.outputs["Value"], half.inputs[0])
    uv.links.new(half.outputs[0], combine.inputs["Y"])
    uv.links.new(combine.outputs[0], output.inputs["Toon UV"])

    if unlit:
        color = next(n for n in shader.nodes if n.type == "GROUP_OUTPUT").inputs["Color"].links[0].from_socket
        emission = node(shader, "ShaderNodeEmission", "unlit")
        shader.links.new(color, emission.inputs["Color"])
        shader.links.new(emission.outputs[0], _final_mix(shader).inputs[2])


def _final_mix(shader):
    return next(n for n in shader.nodes if n.type == "GROUP_OUTPUT").inputs["Shader"].links[0].from_node


def reset_mmd_shading():
    """Return the shared MMD node groups to the state the importer creates."""
    uv = bpy.data.node_groups.get("MMDTexUV")
    shader = bpy.data.node_groups.get("MMDShaderDev")
    for tree in filter(None, (uv, shader)):
        for n in [n for n in tree.nodes if n.name.startswith("mmdlib_")]:
            tree.nodes.remove(n)
    if uv:
        mapping = next(n for n in uv.nodes if n.type == "MAPPING")
        uv.links.new(mapping.outputs[0], next(n for n in uv.nodes if n.type == "GROUP_OUTPUT").inputs["Toon UV"])
    if shader:
        lit = next(n for n in shader.nodes if n.type == "MIX_SHADER" and n != _final_mix(shader))
        shader.links.new(lit.outputs[0], _final_mix(shader).inputs[2])


# --------------------------------------------------------------------------
# Preview rendering
# --------------------------------------------------------------------------


def eevee_id():
    return "BLENDER_EEVEE" if bpy.app.version >= (5, 0) else "BLENDER_EEVEE_NEXT"


def setup_preview(obj=None, resolution=(720, 1280), framing="full", samples=16, azimuth=0.0, margin=1.1, ambient=0.32, background=None):
    """Camera, front key light, soft world and Standard view transform.

    framing: 'full', 'bust' or 'face'. azimuth: camera angle in degrees around the model.
    ambient: grey level of the world light. background: visible RGB, independent of it.
    """
    scene = bpy.context.scene
    r = scene.render
    r.engine = eevee_id()
    r.resolution_x, r.resolution_y, r.resolution_percentage = *resolution, 100
    scene.eevee.taa_render_samples = samples
    scene.view_settings.view_transform = "Standard"  # AgX/Filmic wash out MMD colours
    scene.view_settings.look = "None"

    world = scene.world or bpy.data.worlds.new("MMD Preview")
    scene.world = world
    if bpy.app.version < (5, 0):
        world.use_nodes = True
    _preview_world(world, ambient, background or (0.32, 0.32, 0.32))
    camera = frame_camera(obj, framing, azimuth, margin)

    sun = bpy.data.objects.get("MMD Preview Key")
    if sun is None:
        sun = bpy.data.objects.new("MMD Preview Key", bpy.data.lights.new("MMD Preview Key", "SUN"))
        scene.collection.objects.link(sun)
    # Low and near the camera: a high sun puts the fringe's shadow across the face.
    sun.rotation_euler = (math.radians(75), 0, math.radians(azimuth + 20))
    sun.data.energy = 2.5
    sun.data.angle = math.radians(5)
    return camera


def frame_camera(obj=None, framing="full", azimuth=0.0, margin=1.1):
    """Point the preview camera at the model as it is on the current frame."""
    scene = bpy.context.scene
    resolution = scene.render.resolution_x, scene.render.resolution_y
    low, high = _bounds(obj)
    center = (low + high) / 2
    height = high.z - low.z
    if framing != "full":
        head = head_position("頭", obj)
        height = {"bust": 0.42, "face": 0.22}[framing] * height
        center = Vector((head.x, head.y, head.z + {"bust": -0.1, "face": 0.06}[framing] * (high.z - low.z)))

    camera = bpy.data.objects.get("MMD Preview Camera")
    if camera is None:
        camera = bpy.data.objects.new("MMD Preview Camera", bpy.data.cameras.new("MMD Preview Camera"))
        scene.collection.objects.link(camera)
    camera.data.lens = 85
    camera.data.sensor_fit = "VERTICAL"
    fov = 2 * math.atan(camera.data.sensor_height / 2 / camera.data.lens)
    aspect = resolution[0] / resolution[1]
    width = (high.x - low.x) if framing == "full" else height * 0.6
    distance = max(height, width / aspect) * margin / 2 / math.tan(fov / 2) + (high.y - low.y) / 2
    turn = Matrix.Rotation(math.radians(azimuth), 3, "Z")
    camera.location = center + turn @ Vector((0, -distance, 0))
    camera.rotation_euler = (math.radians(90), 0, math.radians(azimuth))
    camera.data.clip_end = max(100, distance * 4)
    scene.camera = camera
    return camera


LOOKS = ("mmd", "flat", "toon", "realistic")


def setup_look(obj=None, look="mmd", **preview):
    """setup_preview() plus materials and engine for one of LOOKS.

    mmd: MMD's own shading with outlines. flat: Workbench. toon: Append's cel preset.
    realistic: Principled materials in Cycles. 'flat' and 'toon' need MMD Tools Append.
    'realistic' replaces the MMD shader for good, so work on a copy or save first.
    """
    if look not in LOOKS:
        raise MMDError(f"Unknown look '{look}'; use one of {LOOKS}")
    root = root_of(obj)
    if look == "toon":
        preview.setdefault("ambient", 0.05)
    camera = setup_preview(root, **preview)
    key = bpy.data.objects["MMD Preview Key"]
    if look == "mmd":
        set_mmd_shading()
        select(root)
        bpy.ops.mmd_tools.edge_preview_setup(action="CREATE")
    elif look == "flat":
        for material, alpha in material_alpha(root).items():
            material.diffuse_color[3] = alpha  # Workbench ignores nodes, and so material morphs
        select(root)
        bpy.ops.mmd_tools_append.setup_render_engine_for_workbench()
    elif look == "toon":
        apply_toon(root)
        set_mmd_shading(key, unlit=False)
    else:
        convert_to_principled(root)
        use_cycles(max(64, preview.get("samples", 0)))
        key.data.angle = math.radians(25)
        rim = bpy.data.objects.get("MMD Preview Rim")
        if rim is None:
            rim = bpy.data.objects.new("MMD Preview Rim", bpy.data.lights.new("MMD Preview Rim", "SUN"))
            bpy.context.scene.collection.objects.link(rim)
        rim.rotation_euler = (math.radians(60), 0, math.radians(preview.get("azimuth", 0) + 205))
        key.data.energy, rim.data.energy = 2.0, 1.0
    return camera


def use_cycles(samples=64):
    """Switch to Cycles on the best GPU. Returns the device type, 'CPU' when there is none.

    With --factory-startup no GPU is configured and Cycles silently renders on the CPU.
    """
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.transparent_max_bounces = 32  # stacked alpha hair and lashes
    preferences = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            preferences.compute_device_type = kind
        except TypeError:
            continue
        preferences.get_devices()
        if any(d.type == kind for d in preferences.devices):
            for d in preferences.devices:
                d.use = d.type == kind
            scene.cycles.device = "GPU"
            return kind
    preferences.compute_device_type = "NONE"
    scene.cycles.device = "CPU"
    return "CPU"


def _preview_world(world, ambient, backdrop):
    """World that lights with ``ambient`` but shows ``backdrop`` to the camera."""
    tree = world.node_tree
    tree.nodes.clear()
    path, light, seen, mix, output = (tree.nodes.new(k) for k in ("ShaderNodeLightPath", "ShaderNodeBackground", "ShaderNodeBackground", "ShaderNodeMixShader", "ShaderNodeOutputWorld"))
    light.inputs[0].default_value = (ambient, ambient, ambient, 1)
    seen.inputs[0].default_value = (*backdrop[:3], 1)
    tree.links.new(path.outputs["Is Camera Ray"], mix.inputs[0])
    tree.links.new(light.outputs[0], mix.inputs[1])
    tree.links.new(seen.outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], output.inputs[0])
    world.color = backdrop[:3]  # Workbench


def _bounds(obj=None):
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = []
    for ob in meshes(obj):
        if ob.hide_render:
            continue
        evaluated = ob.evaluated_get(depsgraph)
        points.extend(evaluated.matrix_world @ Vector(c) for c in evaluated.bound_box)
    if not points:
        raise MMDError("Model has no visible mesh")
    low = Vector(min(p[i] for p in points) for i in range(3))
    high = Vector(max(p[i] for p in points) for i in range(3))
    return low, high


def render_still(path, frame=None):
    scene = bpy.context.scene
    if frame is not None:
        scene.frame_set(frame)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = os.path.abspath(path)
    bpy.ops.render.render(write_still=True)
    return scene.render.filepath
