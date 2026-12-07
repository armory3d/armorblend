import os

import bpy

import arm
import arm.utils

if arm.is_reload(__name__):
    arm.utils = arm.reload_module(arm.utils)
else:
    arm.enable_reload(__name__)


def write_trait_c(class_path):
    """Writes a blank C trait script into the project sources."""
    wrd = bpy.data.worlds['Arm']
    path_components = class_path.split('.')
    class_name = path_components[-1]
    package_path = os.sep.join([arm.utils.get_fp(), 'Sources', arm.utils.safestr(wrd.arm_project_package)] + path_components[:-1])
    if not os.path.exists(package_path):
        os.makedirs(package_path)
    with open(os.path.join(package_path, class_name + '.c'), 'w', encoding='utf-8') as f:
        f.write(
f"""// Trait script, played by the ArmorPaint player
// The functions are prefixed with the trait name, the api is listed by `ArmorPaint --api`
// Properties show up in Blender: // @prop float speed = 1.0

void {class_name}_update() {{
\t// object_t *o = trait_object();
}}

void {class_name}_init() {{
\ttrait_notify_on_update({class_name}_update);
\t// trait_notify_on_remove({class_name}_remove);
}}
""")
