import math
import re
import arm.utils

if arm.is_reload(__name__):
    arm.utils = arm.reload_module(arm.utils)
else:
    arm.enable_reload(__name__)

# Type aliases for type hints to make it easier to see which kind of
# shader data type is stored in a string
floatstr = str
vec3str = str

# GLSL -> Kong type mapping
KONG_TYPE_MAP = {
    'vec2': 'float2',
    'vec3': 'float3',
    'vec4': 'float4',
    'mat3': 'float3x3',
    'mat4': 'float4x4',
    'ivec2': 'int2',
    'ivec3': 'int3',
    'ivec4': 'int4',
    'uvec2': 'uint2',
    'uvec3': 'uint3',
    'uvec4': 'uint4',
    'sampler2D': 'tex2d',
    'sampler2DShadow': 'tex2d',
    'samplerCube': 'tex2d',
    'samplerCubeShadow': 'tex2d',
    'sampler3D': 'tex2d',
    'bool': 'int',
}


def kong_type(glsl_type: str) -> str:
    return KONG_TYPE_MAP.get(glsl_type, glsl_type)


def kong_float(v) -> str:
    """Formats a numeric value as a Kong-safe decimal float literal (no scientific notation)."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if math.isnan(f) or math.isinf(f):
        return '0.0'
    s = repr(f)
    if 'e' in s or 'E' in s:
        s = f'{f:.10f}'.rstrip('0')
        if s.endswith('.'):
            s += '0'
        if s == '-0.0':
            s = '0.0'
    elif '.' not in s:
        s += '.0'
    return s


def _strip_qualifiers(decl: str) -> tuple[str, str]:
    """Parses '[flat] <type> <name>' into (kong_type, name)."""
    tokens = decl.strip().split()
    while len(tokens) > 2 and tokens[0] in ('flat', 'const', 'smooth', 'noperspective', 'in', 'out', 'uniform'):
        tokens.pop(0)
    if len(tokens) < 2:
        return 'float', tokens[0] if tokens else ''
    return kong_type(tokens[-2]), tokens[-1]


class ShaderData:

    def __init__(self, material):
        self.material = material
        self.sd = {}
        self.data = {'shader_datas': [self.sd]}
        self.matname = arm.utils.safesrc(arm.utils.asset_name(material))
        self.sd['name'] = self.matname + '_data'
        self.sd['next_pass'] = ''
        self.sd['contexts'] = []

    def add_context(self, props) -> 'ShaderContext':
        con = ShaderContext(self.material, self.sd, props)
        if con not in self.sd['contexts']:
            self.sd['contexts'].append(con.get())
        return con

    def get(self):
        return self.data


class ShaderContext:

    def __init__(self, material, shader_data, props):
        self.vert = None
        self.frag = None
        self.material = material
        self.matname = arm.utils.safesrc(arm.utils.asset_name(material))
        self.shader_data = shader_data
        self.data = {}
        self.data['name'] = props['name']
        self.data['depth_write'] = props['depth_write']
        self.data['compare_mode'] = props['compare_mode']
        self.data['cull_mode'] = props['cull_mode']
        if 'vertex_elements' in props:
            self.data['vertex_elements'] = props['vertex_elements']
        else:
            self.data['vertex_elements'] = [{'name': 'pos', 'data': 'short4norm'}, {'name': 'nor', 'data': 'short2norm'}]  # (p.xyz, n.z), (n.xy)
        if 'blend_source' in props:
            self.data['blend_source'] = props['blend_source']
        if 'blend_destination' in props:
            self.data['blend_destination'] = props['blend_destination']
        if 'blend_operation' in props:
            self.data['blend_operation'] = props['blend_operation']
        if 'alpha_blend_source' in props:
            self.data['alpha_blend_source'] = props['alpha_blend_source']
        if 'alpha_blend_destination' in props:
            self.data['alpha_blend_destination'] = props['alpha_blend_destination']
        if 'alpha_blend_operation' in props:
            self.data['alpha_blend_operation'] = props['alpha_blend_operation']
        if 'color_writes_red' in props:
            self.data['color_writes_red'] = props['color_writes_red']
        if 'color_writes_green' in props:
            self.data['color_writes_green'] = props['color_writes_green']
        if 'color_writes_blue' in props:
            self.data['color_writes_blue'] = props['color_writes_blue']
        if 'color_writes_alpha' in props:
            self.data['color_writes_alpha'] = props['color_writes_alpha']
        if 'color_attachments' in props:
            self.data['color_attachments'] = props['color_attachments']

        self.data['texture_units'] = []
        self.tunits = self.data['texture_units']
        self.data['constants'] = []
        self.constants = self.data['constants']

    def add_elem(self, name, data):
        elem = {'name': name, 'data': data}
        if elem not in self.data['vertex_elements']:
            self.data['vertex_elements'].append(elem)
            self.sort_vs()

    def sort_vs(self):
        vs = []
        ar = ['pos', 'nor', 'tex', 'tex1', 'morph', 'col', 'tang', 'bone', 'weight', 'ipos', 'irot', 'iscl']
        for ename in ar:
            elem = self.get_elem(ename)
            if elem is not None:
                vs.append(elem)
        self.data['vertex_elements'] = vs

    def is_elem(self, name):
        for elem in self.data['vertex_elements']:
            if elem['name'] == name:
                return True
        return False

    def get_elem(self, name):
        for elem in self.data['vertex_elements']:
            if elem['name'] == name:
                return elem
        return None

    def get(self):
        return self.data

    def add_constant(self, ctype, name, link=None):
        for c in self.constants:
            if c['name'] == name:
                return

        ktype = ctype if ctype == 'floats' else kong_type(ctype)
        c = {'name': name, 'type': ktype}
        if link is not None:
            c['link'] = link
        self.constants.append(c)

    def add_texture_unit(self, name, link=None, is_image=None,
                         addr_u=None, addr_v=None,
                         filter_min=None, filter_mag=None, mipmap_filter=None):
        for c in self.tunits:
            if c['name'] == name:
                return

        c = {'name': name}
        if link is not None:
            c['link'] = link
        if is_image is not None:
            c['is_image'] = is_image
        if addr_u is not None:
            c['addressing_u'] = addr_u
        if addr_v is not None:
            c['addressing_v'] = addr_v
        if filter_min is not None:
            c['filter_min'] = filter_min
        if filter_mag is not None:
            c['filter_mag'] = filter_mag
        if mipmap_filter is not None:
            c['mipmap_filter'] = mipmap_filter

        self.tunits.append(c)

    def make_vert(self, custom_name: str = None):
        if custom_name is None:
            self.data['vertex_shader'] = self.matname + '_' + self.data['name'] + '.vert'
        else:
            self.data['vertex_shader'] = custom_name + '.vert'
        self.vert = Shader(self, 'vert')
        return self.vert

    def make_frag(self, custom_name: str = None):
        if custom_name is None:
            self.data['fragment_shader'] = self.matname + '_' + self.data['name'] + '.frag'
        else:
            self.data['fragment_shader'] = custom_name + '.frag'
        self.frag = Shader(self, 'frag')
        return self.frag

    @staticmethod
    def _elem_kong_type(data: str) -> str:
        if data in ('float1', 'short1norm'):
            return 'float'
        if data in ('float2', 'short2norm'):
            return 'float2'
        if data == 'float3':
            return 'float3'
        return 'float4'

    def get_shader(self) -> str:
        """Generates a unified Kong .shader source containing both vert() and frag()."""
        vert = self.vert
        frag = self.frag

        parts: list[str] = []

        # 1. struct vert_in
        vert_in_fields: list[tuple[str, str]] = []
        for elem in self.data['vertex_elements']:
            vert_in_fields.append((self._elem_kong_type(elem['data']), elem['name']))
        s_in = 'struct vert_in {\n'
        for ftype, fname in vert_in_fields:
            s_in += f'\t{ftype} {fname};\n'
        s_in += '};\n'
        parts.append(s_in)

        # 2. struct vert_out (always starts with float4 pos)
        vert_out_fields: list[tuple[str, str]] = []
        seen_outs: set[str] = {'pos'}
        if vert is not None:
            for out_decl in vert.outs:
                ftype, fname = _strip_qualifiers(out_decl)
                if fname and fname not in seen_outs:
                    seen_outs.add(fname)
                    vert_out_fields.append((ftype, fname))
        s_out = 'struct vert_out {\n\tfloat4 pos;\n'
        for ftype, fname in vert_out_fields:
            s_out += f'\t{ftype} {fname};\n'
        s_out += '};\n'
        parts.append(s_out)

        # 3. Collect cbuffer constants and tex2d textures from vert + frag
        cbuffer_fields: list[tuple[str, str]] = []
        seen_cbuf: set[str] = set()
        textures: list[str] = []
        seen_tex: set[str] = set()

        for sh in (vert, frag):
            if sh is None:
                continue
            for u in sh.uniforms:
                utype, uname = _strip_qualifiers(u)
                if utype == 'tex2d':
                    if uname not in seen_tex:
                        seen_tex.add(uname)
                        textures.append(uname)
                else:
                    base_name = uname.split('[', 1)[0]
                    if base_name not in seen_cbuf:
                        seen_cbuf.add(base_name)
                        cbuffer_fields.append((utype, uname))

        if len(cbuffer_fields) > 0:
            s_cb = 'cbuffer constants {\n'
            for utype, uname in cbuffer_fields:
                s_cb += f'\t{utype} {uname};\n'
            s_cb += '};\n'
            parts.append(s_cb)

        if len(textures) > 0:
            s_tex = 'sampler sampler_linear;\n'
            for tname in textures:
                s_tex += f'tex2d {tname};\n'
            parts.append(s_tex)

        # 4. Global scalar constants
        all_code_parts: list[str] = []
        for sh in (vert, frag):
            if sh is None:
                continue
            all_code_parts.extend(sh.functions.values())
            all_code_parts.extend([sh.main_attribs, sh.main_textures, sh.main_normal, sh.main_init, sh.main])
        all_code = '\n'.join(all_code_parts)

        consts: list[str] = []
        seen_consts: set[str] = set()
        if re.search(r'\bPI\b', all_code):
            consts.append('const float PI = 3.1415926535;')
            seen_consts.add('PI')
        if re.search(r'\bPI2\b', all_code):
            consts.append('const float PI2 = 6.283185307;')
            seen_consts.add('PI2')

        for sh in (vert, frag):
            if sh is None:
                continue
            for cdecl in sh.constants:
                cname = cdecl.split('=')[0].strip().split()[-1]
                if cname not in seen_consts:
                    seen_consts.add(cname)
                    consts.append(f'const {cdecl};')

        if len(consts) > 0:
            parts.append('\n'.join(consts) + '\n')

        # 5. Helper functions (deduplicated across vert and frag)
        funcs: list[str] = []
        seen_funcs: set[str] = set()
        for sh in (vert, frag):
            if sh is None:
                continue
            for fname, fbody in sh.functions.items():
                if fname not in seen_funcs:
                    seen_funcs.add(fname)
                    funcs.append(fbody.strip())
        if len(funcs) > 0:
            parts.append('\n\n'.join(funcs) + '\n')

        # 6. vert() function
        if vert is not None:
            v_body = 'vert_out vert(vert_in input) {\n'
            v_body += '\tvert_out output;\n'
            v_body += vert.main_attribs
            v_body += vert.main_textures
            v_body += vert.main_normal
            v_body += vert.main_init
            v_body += vert.main
            v_body += '\treturn output;\n'
            v_body += '}\n'
            parts.append(v_body)

        # 7. frag() function
        if frag is not None:
            out_count = frag.frag_out_count
            if out_count <= 0:
                ret_type = 'void'
            elif out_count == 1:
                ret_type = 'float4'
            else:
                ret_type = f'float4[{out_count}]'

            f_body = f'{ret_type} frag(vert_out input) {{\n'
            # Unpack vert_out fields into local variables for fragment code
            for ftype, fname in vert_out_fields:
                f_body += f'\t{ftype} {fname} = input.{fname};\n'
            if out_count == 1:
                f_body += '\tfloat4 output = float4(0.0, 0.0, 0.0, 1.0);\n'
            elif out_count > 1:
                f_body += f'\tfloat4 output[{out_count}];\n'
            f_body += frag.main_attribs
            f_body += frag.main_textures
            f_body += frag.main_normal
            f_body += frag.main_init
            f_body += frag.main
            if out_count > 0:
                f_body += '\treturn output;\n'
            f_body += '}\n'
            parts.append(f_body)

        return '\n'.join(parts)


class Shader:
    def __init__(self, context, shader_type):
        self.context = context
        self.shader_type = shader_type
        self.ins = []
        self.outs = []
        self.uniforms = []
        self.constants = []
        self.functions = {}
        self.main = ''
        self.main_init = ''
        self.main_normal = ''
        self.main_textures = ''
        self.main_attribs = ''
        self.write_pre = False
        self.write_normal = 0
        self.write_textures = 0
        self.tab = 1
        self.lock = False
        # Number of fragment color outputs: 0=void (depth/shadow), 1=float4, 2/3=float4[N]
        self.frag_out_count = 1

    def add_out(self, s):
        # Handle fragColor MRT declarations cleanly
        if self.shader_type == 'frag':
            m = re.search(r'fragColor\s*\[\s*(\d+)\s*\]', s)
            if m:
                self.frag_out_count = int(m.group(1))
                return
            if 'fragColor' in s:
                self.frag_out_count = 1
                return
        ftype, fname = _strip_qualifiers(s)
        norm = f'{ftype} {fname}'
        if norm not in self.outs:
            self.outs.append(norm)

    def add_uniform(self, s, link=None,
                    tex_addr_u=None, tex_addr_v=None,
                    tex_filter_min=None, tex_filter_mag=None,
                    tex_mipmap_filter=None):
        ar = s.strip().split(' ')
        raw_type = ar[-2]
        uname = ar[-1]
        utype = kong_type(raw_type)
        is_tex = raw_type.startswith('sampler') or raw_type.startswith('image') or raw_type.startswith('uimage') or utype == 'tex2d'
        if is_tex:
            is_image = True if (raw_type.startswith('image') or raw_type.startswith('uimage')) else None
            if uname.endswith(']'):  # Array of samplers - sampler2D mySamplers[2]
                for i in range(int(uname[-2])):
                    uname_array = uname[:-2] + str(i) + ']'
                    self.context.add_texture_unit(
                        uname_array, link, is_image,
                        tex_addr_u, tex_addr_v,
                        tex_filter_min, tex_filter_mag, tex_mipmap_filter)
            else:
                self.context.add_texture_unit(
                    uname, link, is_image,
                    tex_addr_u, tex_addr_v,
                    tex_filter_min, tex_filter_mag, tex_mipmap_filter)
        else:
            ctype = utype
            cname = uname
            if '[' in uname:
                cname = uname.split('[', 1)[0]
                if raw_type in ('float', 'vec4', 'float4', 'mat4', 'float4x4'):
                    ctype = 'floats'
            self.context.add_constant(ctype, cname, link=link)

        norm_decl = f'{utype} {uname}'
        if norm_decl not in self.uniforms:
            self.uniforms.append(norm_decl)

    def add_const(self, type_str: str, name: str, value_str: str):
        """Add a scalar constant at global scope (`const float ... = ...;`)."""
        ktype = kong_type(type_str)
        self.constants.append(f'{ktype} {name} = {value_str}')

    def add_function(self, s):
        fname = s.strip().split('(', 1)[0]
        if fname in self.functions:
            return
        self.functions[fname] = s

    def contains(self, s):
        return s in self.main or \
               s in self.main_init or \
               s in self.main_normal or \
               s in self.ins or \
               s in self.main_textures or \
               s in self.main_attribs

    def write_init(self, s, unique=True):
        """Prepend to the main function. If `unique` is true (default), look for other occurences first."""
        if unique and self.contains(s):
            return
        self.main_init = '\t' + s + '\n' + self.main_init

    def write(self, s):
        if self.lock:
            return
        if self.write_textures > 0:
            self.main_textures += '\t' * 1 + s + '\n'
        elif self.write_normal > 0:
            self.main_normal += '\t' * 1 + s + '\n'
        elif self.write_pre:
            self.main_init += '\t' * 1 + s + '\n'
        else:
            self.main += '\t' * self.tab + s + '\n'

    def write_attrib(self, s):
        self.main_attribs += '\t' + s + '\n'
