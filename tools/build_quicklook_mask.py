#!/usr/bin/env python3
"""Quick Look RealityKit depth-only occluder experiment with one full LUX GLB.

Based on Needle Engine USDZ exporter's RealityKit MaterialX output shader:
ND_realitykit_occlusion_surfaceshader (iOS 18+; actual Quick Look device test
still required). The opaque grey blockers are removed entirely. Resizing moves
only the occlusion cube and trim, never the original mesh. Buttons are independent.
"""
from pathlib import Path
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build_quicklook_profile import load_original, clipped_mesh, material, cube, pack_usdz, B as OLD_B
from build_quicklook_profile import triple
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "quicklook"
WOOD = (ROOT / "Textures/Heartwood/LAP HEARTWOOD.jpg").read_bytes()
TRIM = (ROOT / "Textures/Heartwood/TRIM HEARTWOOD.jpg").read_bytes()
assert WOOD[:2] == TRIM[:2] == b"\xff\xd8"
# Existing exporter methods refer to B='/LUXRealLap', reuse the same name.
B = "/LUXRealLap"
START_WIDTH = (0.80,1.40,2.00)
SHIFT = .60
FULL = (-5.72446,-2.93751,5.72446,2.93751)

def slab_mesh(name,x0,x1,z0,z1,depth=.62,material_name="Mask",color=False):
    """Closed volume using a depth-only RealityKit occlusion material.

    The volume intersects the sample exterior and covers both sides, so the
    shader can write depth from either camera approach to hide LUX geometry.
    """
    midx=(x0+x1)/2
    midz=(z0+z1)/2
    width=x1-x0
    height=z1-z0
    if width<=0 or height<=0:
        raise ValueError("Invalid matte bounds")
    return f'''def Cube "{name}"
{{
    double size = 1
    double3 xformOp:translate = {triple((midx,0,midz))}
    double3 xformOp:scale = {triple((width,depth,height))}
    uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:scale"]
    rel material:binding = <{B}/Materials/{material_name}>
}}
'''


def plain_mat(name,rgb,opacity=1.0):
    return f'''def Material "{name}"
{{
    token outputs:surface.connect = <{B}/Materials/{name}/PBR.outputs:surface>
    def Shader "PBR"
    {{
        uniform token info:id = "UsdPreviewSurface"
        color3f inputs:diffuseColor = {triple(rgb)}
        float inputs:roughness = 0.9
        float inputs:opacity = {opacity}
        token outputs:surface
    }}
}}
'''

def realitykit_occlusion_mat(name="Mask"):
    """Apple RealityKit occlusion shader used by Needle Engine USDZ Exporter.

    Avoid UsdPreviewSurface: reducing opacity to zero makes a transparent
    material and does NOT write the depth needed for invisible occlusion.
    """
    return f'''def Material "{name}"
{{
    token outputs:mtlx:surface.connect = <{B}/Materials/{name}/Occlusion.outputs:out>
    def Shader "Occlusion"
    {{
        uniform token info:id = "ND_realitykit_occlusion_surfaceshader"
        token outputs:out
    }}
}}
'''

def mask_xform(name, slab, trim, offset, axis, shift):
    """A static local edge. Quick Look TransformAction moves it on tap."""
    pos = triple(offset)
    group = f'''def Xform "{name}"
{{
    double3 xformOp:translate = {pos}
    uniform token[] xformOpOrder = ["xformOp:translate"]
'''
    return group + slab + trim + "}\n"

def scene_usd(original,visible_right):
    mesh = clipped_mesh("FullOriginalGLB",original,FULL,"Wood")
    x=visible_right
    a=f'''#usda 1.0
(
 defaultPrim = "LUXRealLap"
 metersPerUnit = 1
 upAxis = "Y"
)
def Xform "LUXRealLap" (
 prepend apiSchemas = ["Preliminary_AnchoringAPI"]
)
{{
 uniform token preliminary:anchoring:type = "plane"
 uniform token preliminary:planeAnchoring:alignment = "vertical"
 def Scope "Materials" {{
{material("Wood","wood.jpg",.81)}
{material("Trim","trim.jpg",.65)}
{realitykit_occlusion_mat()}
{plain_mat("Handle",(.97,.97,.93))}
 }}
 def Xform "OriginalProduct" {{
 {mesh}
 }}
 def Xform "Masks" {{
'''
    # Four independent local mask translations. Other content stays absolutely
    # fixed. Axis 0 = wall X, axis 2 = wall Z (vertical).
    # Static buttons are added separately, well in front of the mask slabs.
    a += mask_xform(
        "Left",
        slab_mesh("Matte", -5.2, 0, -3.1, 3.1),
        slab_mesh("EdgeTrim", 0, .025, -.55, .55, .69, "Trim"),
        (-.80, 0, 0), 0, -.60
    )
    a += mask_xform(
        "Right",
        slab_mesh("Matte", 0, 6.3, -3.1, 3.1),
        slab_mesh("EdgeTrim", -.025, 0, -.55, .55, .69, "Trim"),
        (x, 0, 0), 0, .60
    )
    a += mask_xform(
        "Upper",
        slab_mesh("Matte", -6, 6, 0, 2.55),
        slab_mesh("EdgeTrim", -.8, .8, -.025, 0, .69, "Trim"),
        (0, 0, .55), 2, .30
    )
    a += mask_xform(
        "Lower",
        slab_mesh("Matte", -6, 6, -2.55, 0),
        slab_mesh("EdgeTrim", -.8, .8, 0, .025, .69, "Trim"),
        (0, 0, -.55), 2, -.30
    )
    a += '}\n' # Masks
    # Static edge control buttons in front of ALL occlusion volumes.
    # Unlike the prior four, these are NOT children of animated Xforms.
    a += 'def Xform "EdgeControls" {\n'
    for side, pos in (
        ("Left", (-.80, 1.05, 0)),
        ("Right", (x, 1.05, 0)),
        ("Upper", (0, 1.05, .55)),
        ("Lower", (0, 1.05, -.55)),
    ):
        a += cube(side, pos, (.32, .18, .32), (.97, .97, .93))
    a += '}\n'
    # Relative transform targets: each tap shifts one edge and its visible
    # control together. These are pure local deltas, never world/anchor poses.
    a += '''def Xform "ResizeDeltas"
{
    def Xform "Left"
    {
        double3 xformOp:translate = (-0.25, 0, 0)
        uniform token[] xformOpOrder = ["xformOp:translate"]
    }
    def Xform "Right"
    {
        double3 xformOp:translate = (0.25, 0, 0)
        uniform token[] xformOpOrder = ["xformOp:translate"]
    }
    def Xform "Upper"
    {
        double3 xformOp:translate = (0, 0, 0.15)
        uniform token[] xformOpOrder = ["xformOp:translate"]
    }
    def Xform "Lower"
    {
        double3 xformOp:translate = (0, 0, -0.15)
        uniform token[] xformOpOrder = ["xformOp:translate"]
    }
}
'''
    # Keep all interactive behaviors INSIDE the USDZ default prim. Previous
    # builds placed them beside the default prim and could load the animations
    # while failing to register ANY Quick Look tap behavior.
    a += 'def Xform "TapProof" {\n'
    a += cube("TouchCube", (0, .85, .19), (.29, .15, .29), (.12, .95, .22))
    a += '}\n'
    # Unambiguous tap-only verification: one large, unobstructed green cube
    # bounces on tap independently of the four masked animations.
    a += f'''def Preliminary_Behavior "TapProofBehavior"
{{
    rel triggers = [<Tap>]
    rel actions = [<Bounce>]
    def Preliminary_Trigger "Tap"
    {{
        uniform token info:id = "TapGesture"
        rel affectedObjects = [<{B}/TapProof/TouchCube>]
    }}
    def Preliminary_Action "Bounce"
    {{
        uniform token info:id = "Emphasize"
        uniform token motionType = "bounce"
        uniform token style = "basic"
        uniform double duration = 0.35
        rel affectedObjects = [<{B}/TapProof/TouchCube>]
    }}
}}
'''
    # The meaningful control: tap the white button -> move the corresponding
    # invisible mask AND the button by the same relative delta. Repeated taps
    # continue stepping the boundary outward. The original LUX mesh and the
    # anchored root are never affected.
    for side in ("Left", "Right", "Upper", "Lower"):
        a += f'''def Preliminary_Behavior "TapResize{side}"
{{
    rel triggers = [<Tap>]
    rel actions = [<Resize>]
    def Preliminary_Trigger "Tap"
    {{
        uniform token info:id = "TapGesture"
        rel affectedObjects = [<{B}/EdgeControls/{side}>]
    }}
    def Preliminary_Action "Resize"
    {{
        uniform token info:id = "Transform"
        rel affectedObjects = [<{B}/Masks/{side}>, <{B}/EdgeControls/{side}>]
        rel xformTarget = [<{B}/ResizeDeltas/{side}>]
        uniform token type = "relative"
        uniform double duration = 0.28
        uniform token easeType = "inout"
    }}
}}
'''
    a += '}\n' # close LUXRealLap AFTER all nested behaviors
    return a

def main():
    original=load_original()
    for i,x in enumerate(START_WIDTH):
        usda=scene_usd(original,x)
        assert usda.count("def Mesh")==1 # one complete original mesh; blockers are closed USD Cubes
        assert usda.count("def Cube")>=9
        assert 'ND_realitykit_occlusion_surfaceshader' in usda
        assert 'token outputs:mtlx:surface.connect' in usda
        assert 'plain_mat("Mask"' not in usda
                                assert usda.count('uniform token info:id = "TapGesture"') == 5
        assert usda.count('uniform token info:id = "Transform"') == 4
        assert usda.count('uniform token type = "relative"') == 4
        assert 'xformOp:translate.timeSamples' not in usda
        assert 'startTimeCode' not in usda
        assert 'def Xform "EdgeControls"' in usda
        assert 'autoPlay = false' in usda
        assert all(f'rel affectedObjects = [<{B}/Masks/{side}>, <{B}/EdgeControls/{side}>]' in usda for side in ('Left','Right','Upper','Lower'))
        assert f'rel affectedObjects = [<{B}/OriginalProduct>' not in usda
        fn=OUT/f"lux-mask-test-{i}.usdz"
        pack_usdz(fn,[("scene.usda",usda.encode("utf-8")),("wood.jpg",WOOD),("trim.jpg",TRIM)])
        print("BUILT",fn,"size",fn.stat().st_size,"right",x)
if __name__=="__main__":
    main()
