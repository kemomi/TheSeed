# TheSeed 5.2 — UE native restoration staging

Status: editor implementation draft, not a playable build. Existing main branch and game-design data are unchanged.

## Verified source package
Local Horunka-S30.apk.1 is a 283571385-byte Android archive. Its assets/main.obb.png is itself ZIP, not an image. It contains Aincrad01/Content/Paks/Aincrad01-Android_ASTC.pak (15968455 bytes), .ucas (146117856 bytes), .utoc (239649 bytes), global.ucas (3206144 bytes), global.utoc (782 bytes). These are cooked resources, not an editable project. No claim of original material graph recovery is made. Do not commit third-party raw resources to this public repository unless authorized.

## Local staging
1. Obtain the authorized uncooked source project or texture/mesh exports and material parameter records. Keep original color space, UVs, channel packing, alpha cutoff, normal convention and source identities. If source is unavailable, record the missing asset instead of using invented textures.
2. Create a UE 5.3+ Third Person project, enable Python Editor Script Plugin, Editor Scripting Utilities and OpenXR. Use the source project's UE version where known. Import the authorized mesh assets, retaining all original material slots.
3. Create a JSON manifest beside the source textures. Schema 1, rights_confirmed=true, materials array. Each material requires name, source_material, model (opaque or masked), textures, constants and bindings. Each texture entry has file, sha256 and optional channel (RGB, R, G, B, A). Constants must document original roughness, metallic and AO when their maps are absent. Masked materials require original opacity_mask_clip. Bindings list mesh (UE asset path), slot (zero-based integer) and slot_name. Set two_sided only when source specifies it.
4. Set THESEED_MANIFEST to the absolute manifest path before launching the editor; run rebuild_materials.py via the editor Python console or Execute Python Script. Run in a clean staging project; partial failure can leave assets behind. Verify report and editor shader errors, then cook Android ASTC.
5. Special graphs (landscape layer blend, water, WPO wind, subsurface foliage, translucent materials, UV transforms, custom material functions) must be rebuilt individually using source evidence. The script deliberately rejects unsupported model types; it cannot infer unsupported original graph details. Compare matching camera angles, exposure, lighting and textures against the source.

## Free character integration
- Baseline: UE Third Person template Manny/Quinn, including skeleton, animation blueprint, locomotion and LODs. Acquire in the local editor project; do not redistribute Epic source assets in public repository.
- Fantasy candidate: Epic Paragon: Greystone, if available free and licensed for this use on Fab. Verify listing and terms before acquiring. Install locally via Epic Games Launcher/Fab, inspect skeleton and animation compatibility. UE IK Rig / IK Retargeter transfers compatible locomotion to the chosen mesh. Retain existing gameplay interfaces; do not replace combat rules or numerical data.
- Use skeletal mesh and animation blueprint inventory in restoration_report.json to verify acquisition. Actual player/NPC blueprint binding, sockets, animation retargeting and camera integration require the runnable gameplay project. First-person VR must keep head tracking independent of the third-person camera; do not drive HMD orientation from animations.

## Acceptance
- Every expected source material and level section accounted for, original texture checksums documented, no silent placeholder substitution.
- Source slot names and mappings match; target material graph compiles without errors; no default checkerboard material.
- Desktop visual comparison and Quest 3 Android ASTC cook; mobile forward shading, MSAA, disable Lumen and desktop-only effects, profile frame timing on physical device (72 Hz = 13.89 ms).
- Existing skills, inventory, AI, NPC dialogue, and camera switching regression tests pass; no claim of successful tests until actual execution.
