"""UE Editor-only, manifest-driven material restoration. No APK extraction.
Run with THESEED_MANIFEST pointing to a locally authorized export manifest.
"""
import hashlib
import json
import os
import re
from pathlib import Path
import unreal as u

ROOT = "/Game/TheSeed/HorunkaNative"
LIB = u.MaterialEditingLibrary
ASSETS = u.EditorAssetLibrary
TOOLS = u.AssetToolsHelpers.get_asset_tools()
ROLES = {
    "base_color": ("MP_BASE_COLOR", "SAMPLERTYPE_COLOR", "TC_DEFAULT", True, "RGB"),
    "normal": ("MP_NORMAL", "SAMPLERTYPE_NORMAL", "TC_NORMALMAP", False, "RGB"),
    "roughness": ("MP_ROUGHNESS", "SAMPLERTYPE_MASKS", "TC_MASKS", False, "R"),
    "metallic": ("MP_METALLIC", "SAMPLERTYPE_MASKS", "TC_MASKS", False, "R"),
    "ao": ("MP_AMBIENT_OCCLUSION", "SAMPLERTYPE_MASKS", "TC_MASKS", False, "R"),
    "emissive": ("MP_EMISSIVE_COLOR", "SAMPLERTYPE_COLOR", "TC_DEFAULT", True, "RGB"),
    "opacity_mask": ("MP_OPACITY_MASK", "SAMPLERTYPE_MASKS", "TC_MASKS", False, "R"),
}
def check(condition, message):
    if not condition:
        raise ValueError(message)

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()

def name_ok(name):
    return isinstance(name, str) and bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name))

def load_asset(path, cls):
    a = ASSETS.load_asset(path)
    check(isinstance(a, cls), "Missing or invalid asset: " + path)
    return a

def preflight(data, base):
    check(data.get("schema") == 1, "Unsupported manifest schema")
    check(data.get("rights_confirmed") is True, "Confirm rights to use the original assets locally")
    mats = data.get("materials", [])
    check(bool(mats), "No material inputs: supply real, authorized source texture exports")
    names, slots, tasks = set(), set(), []
    for row in mats:
        name = row["name"]
        check(name_ok(name) and name not in names, "Invalid/duplicate name: " + str(name))
        names.add(name)
        check(bool(row.get("source_material")), "Missing source material identity: " + name)
        check(row.get("model") in ("opaque", "masked"), "Unsupported shader; use native manual graph: " + name)
        maps = row["textures"]
        check("base_color" in maps, "Missing original base color: " + name)
        check((row["model"] == "masked") == ("opacity_mask" in maps), "Mask/model mismatch: " + name)
        if row["model"] == "masked":
            check(0 <= row["opacity_mask_clip"] <= 1, "Invalid original opacity cutoff")
        constants = row.get("constants", {})
        for role in ("roughness", "metallic", "ao"):
            check(role in maps or role in constants, "Missing original scalar/map: " + name + "/" + role)
            if role in constants:
                check(role not in maps and 0 <= constants[role] <= 1, "Invalid scalar: " + role)
        check(not (set(constants) - {"roughness", "metallic", "ao"}), "Unsupported constant")
        resolved = {}
        for role, spec in maps.items():
            check(role in ROLES, "Unsupported texture input: " + role)
            path = (base / spec["file"]).resolve()
            check(path.is_relative_to(base) and path.is_file(), "Missing local texture: " + str(path))
            check(path.suffix.lower() in (".png", ".tga", ".exr", ".jpg", ".jpeg", ".bmp", ".dds"), "Unsupported texture extension")
            check(digest(path).lower() == spec["sha256"].lower(), "Source hash mismatch: " + str(path))
            output = spec.get("channel", ROLES[role][4])
            check(output in ("RGB", "R", "G", "B", "A"), "Unsupported channel")
            check(output == "RGB" if role in ("base_color", "normal", "emissive") else output != "RGB", "Invalid channel for role")
            check(not ASSETS.does_asset_exist(ROOT + "/Textures/T_" + name + "_" + role), "Texture exists; use clean staging project")
            resolved[role] = (path, output)
        check(not ASSETS.does_asset_exist(ROOT + "/Materials/M_" + name), "Material exists; use clean staging project")
        check(not ASSETS.does_asset_exist(ROOT + "/Materials/MI_" + name), "Instance exists; use clean staging project")
        bindings = []
        for bind in row.get("bindings", []):
            path, slot = bind["mesh"], bind["slot"]
            check((path, slot) not in slots, "Duplicate mesh slot assignment")
            slots.add((path, slot))
            mesh = load_asset(path, u.StaticMesh)
            materials = mesh.get_editor_property("static_materials")
            check(isinstance(slot, int) and 0 <= slot < len(materials), "Invalid slot: " + path)
            check(str(materials[slot].material_slot_name) == bind["slot_name"], "Material slot name mismatch: " + path)
            bindings.append((mesh, slot))
        tasks.append((row, resolved, bindings))
    return tasks

def texture(name, role, source):
    _, _, compression, srgb, _ = ROLES[role]
    task = u.AssetImportTask()
    for key, value in {
        "filename": str(source), "destination_path": ROOT + "/Textures",
        "destination_name": "T_" + name + "_" + role, "automated": True,
        "replace_existing": False, "save": False
    }.items():
        task.set_editor_property(key, value)
    TOOLS.import_asset_tasks([task])
    imported = task.get_editor_property("imported_object_paths")
    check(len(imported) == 1, "Texture import failed: " + str(source))
    tex = load_asset(imported[0], u.Texture2D)
    tex.set_editor_property("compression_settings", getattr(u.TextureCompressionSettings, compression))
    tex.set_editor_property("srgb", srgb)
    ASSETS.save_loaded_asset(tex, False)
    return tex

def connect(node, output, prop):
    check(LIB.connect_material_property(node, output, getattr(u.MaterialProperty, prop)), "Failed to connect " + prop)

def build(row, maps):
    name = row["name"]
    folder = ROOT + "/Materials"
    mat = TOOLS.create_asset("M_" + name, folder, u.Material, u.MaterialFactoryNew())
    check(mat is not None, "Cannot create material: " + name)
    mat.set_editor_property("two_sided", row.get("two_sided", False))
    mat.set_editor_property("blend_mode", u.BlendMode.BLEND_MASKED if row["model"] == "masked" else u.BlendMode.BLEND_OPAQUE)
    if row["model"] == "masked":
        mat.set_editor_property("opacity_mask_clip_value", row["opacity_mask_clip"])
    for idx, (role, (source, channel)) in enumerate(maps.items()):
        prop, sampler, _, _, _ = ROLES[role]
        tex = texture(name, role, source)
        node = LIB.create_material_expression(mat, u.MaterialExpressionTextureSampleParameter2D, -650, idx * 300)
        node.set_editor_property("parameter_name", role)
        node.set_editor_property("texture", tex)
        node.set_editor_property("sampler_type", getattr(u.MaterialSamplerType, sampler))
        connect(node, channel, prop)
    for idx, (role, value) in enumerate(row.get("constants", {}).items()):
        node = LIB.create_material_expression(mat, u.MaterialExpressionScalarParameter, -300, idx * 120)
        node.set_editor_property("parameter_name", role)
        node.set_editor_property("default_value", value)
        connect(node, "", ROLES[role][0])
    LIB.recompile_material(mat)
    ASSETS.save_loaded_asset(mat, False)
    mi = TOOLS.create_asset("MI_" + name, folder, u.MaterialInstanceConstant, u.MaterialInstanceConstantFactoryNew())
    check(mi is not None, "Cannot create material instance")
    LIB.set_material_instance_parent(mi, mat)
    LIB.update_material_instance(mi)
    ASSETS.save_loaded_asset(mi, False)
    return mi

def character_inventory():
    # Search locally acquired UE assets; do not distribute or substitute characters silently.
    roots = ["/Game/Characters/Mannequins", "/Game/ParagonGreystone"]
    result = {}
    for root in roots:
        meshes, anims = [], []
        if ASSETS.does_directory_exist(root):
            for path in ASSETS.list_assets(root, recursive=True, include_folder=False):
                obj = ASSETS.find_asset_data(path)
                cls = str(obj.get_editor_property("asset_class_path").asset_name)
                if cls == "SkeletalMesh":
                    meshes.append(path)
                elif cls == "AnimBlueprint":
                    anims.append(path)
        result[root] = {"skeletal_meshes": meshes, "animation_blueprints": anims}
    return result

def run():
    manifest = Path(os.environ["THESEED_MANIFEST"]).resolve()
    data = json.loads(manifest.read_text(encoding="utf-8"))
    tasks = preflight(data, manifest.parent)
    report = {"materials": [], "characters": character_inventory(), "shader_validation": "PENDING_TARGET_COOK"}
    # Build all instances before mutating any mesh. Keep staging project under version control.
    built = [(row, build(row, maps), bindings) for row, maps, bindings in tasks]
    for row, mi, bindings in built:
        for mesh, slot in bindings:
            mesh.set_material(slot, mi)
            ASSETS.save_loaded_asset(mesh, False)
        report["materials"].append({"source": row["source_material"], "instance": mi.get_path_name(), "bound_slots": len(bindings)})
    output = manifest.parent / "restoration_report.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    u.log("Restoration assets created; shader cook and visual parity still require verification: " + str(output))

if __name__ == "__main__":
    run()
