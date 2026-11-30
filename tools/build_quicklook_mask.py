#!/usr/bin/env python3
"""Quick Look RealityKit depth-only occluder experiment with one full LUX GLB.

Based on Needle Engine USDZ exporter's RealityKit MaterialX output shader:
ND_realitykit_occlusion_surfaceshader (iOS 18+; actual Quick Look device test
still required). The opaque grey blockers are removed entirely. Resizing moves
only the occlusion cube, its trim and hit target, never the original mesh.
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
    prepend apiSchemas = ["MaterialBindingAPI"]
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

def mask_xform(name,slab,trim=None,offset=0.0,button=None):
    group=f'''def Xform "{name}"
{{
    double3 xformOp:translate = {triple((offset,0,0))}
    uniform token[] xformOpOrder = ["xformOp:translate"]
'''
    group+=slab
    if trim:group+=trim
    if button:group+=button
    return group+"}\n"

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
    # Four depth-only occlusion volumes surround the starting window.
    # No duplicated sections, no texture adjustments, no visible grey.
    a+=mask_xform("Left",slab_mesh("Matte",-6.0,-.8,-3.1,3.1))
    a+=mask_xform("Upper",slab_mesh("Matte",-6,6,.55,3.1))
    a+=mask_xform("Lower",slab_mesh("Matte",-6,6,-3.1,-.55))
    # Right is a moving parent with depth-only mask, trim
    # and a physical button. The animation only translates this mask, not the GLB.
    # Local coords are authored relative to the CURRENT right-edge position.
    # TransformAction target will add +0.60 metres in model X.
    right=slab_mesh("Matte",0,6.3,-3.1,3.1)
    trim=slab_mesh("EdgeTrim",-.025,.0,-.55,.55,.69,"Trim")
    button=cube("Handle",(-.11,.47,0),(.26,.13,.28),(.99,.97,.9))
    a+=mask_xform("Right",right,trim,offset=x,button=button)
    a+='}\n'
    a+=f'''def Xform "Targets"
 {{
   def Xform "NextRight"
   {{
     double3 xformOp:translate = {triple((x+SHIFT,0,0))}
     uniform token[] xformOpOrder = ["xformOp:translate"]
   }}
 }}
'''
    # Close the default prim first: Apple's official tap example declares
    # Preliminary_Behavior at the USD scene ROOT, not inside the model prim.
    a += '}\n'
    # A tap on the physical button should animate the same mask 60cm outward.
    # Valid TransformAction schema: xformTarget relationship to a prim carrying
    # xformOp:translate, and affectedObjects pointing to moving parent.
    a+=f'''def Preliminary_Behavior "TapMoveRightMask"
 {{
   rel triggers = [<Tap>]
   rel actions = [<Entry>]
   def Preliminary_Trigger "Tap" (
      inherits = </TapGestureTrigger>
   )
   {{
      rel affectedObjects = [<{B}/Masks/Right/Handle>]
   }}
   def Preliminary_Action "Entry" (
      inherits = </GroupAction>
   )
   {{
      uniform token type = "parallel"
      rel actions = [<Move>, <ButtonFeedback>]
   }}
   def Preliminary_Action "Move" (
      inherits = </TransformAction>
   )
   {{
      uniform token info:id = "Transform"
      uniform token type = "absolute"
      rel affectedObjects = [<{B}/Masks/Right>]
      rel xformTarget = [<{B}/Targets/NextRight>]
      double duration = 0.8
      uniform token easeType = "inout"
   }}
   def Preliminary_Action "ButtonFeedback" (
      inherits = </EmphasizeAction>
   )
   {{
      uniform token info:id = "Emphasize"
      rel affectedObjects = [<{B}/Masks/Right/Handle>]
      uniform token motionType = "flip"
      double duration = 0.5
   }}
 }}
'''
    return a

def main():
    original=load_original()
    for i,x in enumerate(START_WIDTH):
        usda=scene_usd(original,x)
        assert usda.count("def Mesh")==1 # one complete original mesh; blockers are closed USD Cubes
        assert usda.count("def Cube")>=6
        assert 'ND_realitykit_occlusion_surfaceshader' in usda
        assert 'token outputs:mtlx:surface.connect' in usda
        assert 'plain_mat("Mask"' not in usda
        assert 'uniform token info:id = "Transform"' in usda
        fn=OUT/f"lux-mask-test-{i}.usdz"
        pack_usdz(fn,[("scene.usda",usda.encode("utf-8")),("wood.jpg",WOOD),("trim.jpg",TRIM)])
        print("BUILT",fn,"size",fn.stat().st_size,"right",x)
if __name__=="__main__":
    main()
