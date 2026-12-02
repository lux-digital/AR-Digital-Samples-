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
PROFILE_BTN = (ROOT / "ICONS/profile BTN.png").read_bytes()
PROFILE_ICON = (ROOT / "ICONS/profile icon.png").read_bytes()
PROFILE_SELECTED = (ROOT / "ICONS/profile selected.png").read_bytes()
assert WOOD[:2] == TRIM[:2] == b"\xff\xd8"
assert PROFILE_BTN[:8] == PROFILE_ICON[:8] == PROFILE_SELECTED[:8] == b"\x89PNG\r\n\x1a\n"
# Existing exporter methods refer to B='/LUXRealLap', reuse the same name.
B = "/LUXRealLap"
START_WIDTH = (0.80,1.40,2.00)
SHIFT = .60
FULL = (-5.72446,-2.93751,5.72446,2.93751)

def slab_mesh(name,x0,x1,z0,z1,depth=.08,material_name="Mask",color=False):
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

def ui_material(name,png):
    return f'''def Material "{name}"
{{
    token outputs:surface.connect = <{B}/Materials/{name}/PBR.outputs:surface>
    def Shader "PBR"
    {{
        uniform token info:id = "UsdPreviewSurface"
        color3f inputs:diffuseColor.connect = <{B}/Materials/{name}/Texture.outputs:rgb>
        color3f inputs:emissiveColor.connect = <{B}/Materials/{name}/Texture.outputs:rgb>
        float inputs:opacity.connect = <{B}/Materials/{name}/Texture.outputs:a>
        float inputs:opacityThreshold = 0.01
        float inputs:roughness = 1
        token outputs:surface
    }}
    def Shader "Texture"
    {{
        uniform token info:id = "UsdUVTexture"
        asset inputs:file = @{png}@
        token inputs:sourceColorSpace = "sRGB"
        float2 inputs:st.connect = <{B}/Materials/{name}/ST.outputs:result>
        float3 outputs:rgb
        float outputs:a
    }}
    def Shader "ST"
    {{
        uniform token info:id = "UsdPrimvarReader_float2"
        token inputs:varname = "st"
        float2 outputs:result
    }}
}}
'''

def ui_plane(name,width,height,material_name):
    x=width/2; z=height/2
    pts=[(-x,0,-z),(x,0,-z),(x,0,z),(-x,0,z)]
    return f'''def Mesh "{name}"
{{
    uniform token subdivisionScheme = "none"
    uniform bool doubleSided = true
    int[] faceVertexCounts = [4]
    int[] faceVertexIndices = [0,1,2,3]
    point3f[] points = [{", ".join(triple(q) for q in pts)}]
    texCoord2f[] primvars:st = [(0,0),(1,0),(1,1),(0,1)] (
        interpolation = "vertex"
    )
    rel material:binding = <{B}/Materials/{material_name}>
}}
'''

def triangle_glyph(name, points):
    """Small white double-triangle glyph matching the original web resize control."""
    pts=", ".join(triple(p) for p in points)
    return f'''def Mesh "{name}"
{{
    uniform token subdivisionScheme = "none"
    uniform bool doubleSided = true
    int[] faceVertexCounts = [3]
    int[] faceVertexIndices = [0,1,2]
    point3f[] points = [{pts}]
    rel material:binding = <{B}/Materials/HandleGlyph>
}}
'''

def resize_control(side,pos):
    """Rounded dark puck with the original double-triangle resize glyph."""
    # Use ONE proven glyph shape for all four controls. For top/bottom rotate
    # the complete glyph pair 90 degrees in the wall plane instead of building
    # a second triangle topology (which Quick Look was not rendering reliably).
    a=[(-.052,.030,0),(-.010,.030,.036),(-.010,.030,-.036)]
    b=[(.052,.030,0),(.010,.030,-.036),(.010,.030,.036)]
    rotation = 90 if side in ("Upper","Lower") else 0
    return f'''def Xform "{side}"
{{
    double3 xformOp:translate = {triple(pos)}
    uniform token[] xformOpOrder = ["xformOp:translate"]
    def Sphere "Base"
    {{
        double radius = 1
        double3 xformOp:scale = (0.082, 0.026, 0.082)
        uniform token[] xformOpOrder = ["xformOp:scale"]
        rel material:binding = <{B}/Materials/HandleBase>
    }}
    def Sphere "HitArea"
    {{
        double radius = 1
        double3 xformOp:scale = (0.17, 0.038, 0.17)
        uniform token[] xformOpOrder = ["xformOp:scale"]
        rel material:binding = <{B}/Materials/HitProxy>
    }}
    def Xform "Glyphs"
    {{
        double xformOp:rotateY = {rotation}
        uniform token[] xformOpOrder = ["xformOp:rotateY"]
{triangle_glyph("GlyphA",a)}
{triangle_glyph("GlyphB",b)}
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
{plain_mat("HandleBase",(.055,.055,.055))}
{plain_mat("HandleGlyph",(.98,.98,.98))}
{plain_mat("HitProxy",(.0,.0,.0),0.001)}
{ui_material("ProfileButton","profile-btn.png")}
{ui_material("ProfileIcon","profile-icon.png")}
{ui_material("ProfileSelected","profile-selected.png")}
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
        slab_mesh("EdgeTrim", 0, .0254, -.55, .55, .0254, "Trim"),
        (-.80, 0, 0), 0, -.60
    )
    a += mask_xform(
        "Right",
        slab_mesh("Matte", 0, 6.3, -3.1, 3.1),
        slab_mesh("EdgeTrim", -.0254, 0, -.55, .55, .0254, "Trim"),
        (x, 0, 0), 0, .60
    )
    a += mask_xform(
        "Upper",
        slab_mesh("Matte", -6, 6, 0, 2.55),
        slab_mesh("EdgeTrim", -.8, .8, -.0254, 0, .0254, "Trim"),
        (0, 0, .55), 2, .30
    )
    a += mask_xform(
        "Lower",
        slab_mesh("Matte", -6, 6, -2.55, 0),
        slab_mesh("EdgeTrim", -.8, .8, 0, .0254, .0254, "Trim"),
        (0, 0, -.55), 2, -.30
    )
    a += '}\n' # Masks
    # Boss-demo controls: rounded dark puck with the same outward double-
    # triangle visual language as the original web resize handles.
    # They sit just in front of the occlusion volumes instead of floating far out.
    a += 'def Xform "EdgeControls" {\n'
    for side, pos in (
        ("Left", (-.80, .06, 0)),
        ("Right", (x, .06, 0)),
        ("Upper", (0, .06, .55)),
        ("Lower", (0, .06, -.55)),
    ):
        a += resize_control(side,pos)
    a += '}\n'
    # First recreated Aero-style in-world UI: original PROFILE PNG plus a
    # selected profile item that scales up from almost zero when PROFILE taps.
    a += '''def Xform "Interface"
{
    def Xform "ProfileButton"
    {
        double3 xformOp:translate = (0.48, 0.065, -0.78)
        uniform token[] xformOpOrder = ["xformOp:translate"]
'''
    a += ui_plane("Artwork",.43,.13,"ProfileButton")
    a += '''        def Cube "HitArea"
        {
            double size = 1
            double3 xformOp:scale = (0.49, 0.025, 0.19)
            uniform token[] xformOpOrder = ["xformOp:scale"]
            rel material:binding = <''' + B + '''/Materials/HitProxy>
        }
    }
    def Xform "ProfileMenu"
    {
        double3 xformOp:translate = (0.48, 0.07, -1.00)
        double3 xformOp:scale = (0.001, 0.001, 0.001)
        uniform token[] xformOpOrder = ["xformOp:translate","xformOp:scale"]
'''
    a += ui_plane("SelectedRing",.25,.25,"ProfileSelected")
    a += '''        def Xform "IconOffset"
        {
            double3 xformOp:translate = (0, 0.003, 0)
            uniform token[] xformOpOrder = ["xformOp:translate"]
'''
    a += ui_plane("Icon",.17,.17,"ProfileIcon")
    a += '''        }
    }
}
def Xform "InterfaceTargets"
{
    def Xform "ProfileMenuOpen"
    {
        double3 xformOp:translate = (0.48, 0.07, -1.00)
        double3 xformOp:scale = (1, 1, 1)
        uniform token[] xformOpOrder = ["xformOp:translate","xformOp:scale"]
    }
}
'''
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
    # Interactive behaviors remain inside the USDZ default prim.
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
        rel affectedObjects = [<{B}/EdgeControls/{side}/HitArea>, <{B}/EdgeControls/{side}/Base>, <{B}/EdgeControls/{side}/Glyphs/GlyphA>, <{B}/EdgeControls/{side}/Glyphs/GlyphB>]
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
    a += f'''def Preliminary_Behavior "OpenProfileMenu"
{{
    rel triggers = [<Tap>]
    rel actions = [<Open>]
    def Preliminary_Trigger "Tap"
    {{
        uniform token info:id = "TapGesture"
        rel affectedObjects = [<{B}/Interface/ProfileButton/HitArea>, <{B}/Interface/ProfileButton/Artwork>]
    }}
    def Preliminary_Action "Open"
    {{
        uniform token info:id = "Transform"
        rel affectedObjects = [<{B}/Interface/ProfileMenu>]
        rel xformTarget = [<{B}/InterfaceTargets/ProfileMenuOpen>]
        uniform token type = "absolute"
        uniform double duration = 0.48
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
        assert usda.count("def Mesh")==12 # original + 8 handle glyphs + 3 PNG UI planes
        assert usda.count("def Cube")>=8
        assert 'ND_realitykit_occlusion_surfaceshader' in usda
        assert 'token outputs:mtlx:surface.connect' in usda
        assert 'plain_mat("Mask"' not in usda
        assert usda.count('uniform token info:id = "TapGesture"') == 5
        assert usda.count('uniform token info:id = "Transform"') == 5
        assert usda.count('uniform token type = "relative"') == 4
        assert usda.count('uniform token type = "absolute"') == 1
        assert 'OpenProfileMenu' in usda
        assert 'ProfileMenuOpen' in usda
        assert 'xformOp:translate.timeSamples' not in usda
        assert 'startTimeCode' not in usda
        assert 'def Xform "EdgeControls"' in usda
        assert 'TapProof' not in usda
        assert '0.0254' in usda
        assert 'depth=.08' not in usda  # source-only default; generated USD uses scale values
        assert usda.count('double xformOp:rotateY = 90') == 2
        assert usda.count('double xformOp:rotateY = 0') == 2
        assert usda.count('(0.08,') >= 0
        assert all(f'rel affectedObjects = [<{B}/Masks/{side}>, <{B}/EdgeControls/{side}>]' in usda for side in ('Left','Right','Upper','Lower'))
        assert f'rel affectedObjects = [<{B}/OriginalProduct>' not in usda
        fn=OUT/f"lux-mask-test-{i}.usdz"
        pack_usdz(fn,[("scene.usda",usda.encode("utf-8")),("wood.jpg",WOOD),("trim.jpg",TRIM),
                      ("profile-btn.png",PROFILE_BTN),("profile-icon.png",PROFILE_ICON),
                      ("profile-selected.png",PROFILE_SELECTED)])
        print("BUILT",fn,"size",fn.stat().st_size,"right",x)
if __name__=="__main__":
    main()
