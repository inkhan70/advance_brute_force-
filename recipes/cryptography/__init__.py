"""Local override of python-for-android's cryptography recipe.

p4a master builds cryptography 46.0.3 with Rust (maturin). Its
``src/rust/cryptography-cffi/build.rs`` asks the *host* Python for its
include dirs and compiles ``_openssl.c`` with those headers. On a 64-bit
host that works for arm64-v8a, but for the 32-bit target armeabi-v7a the
host ``pyport.h`` reports LONG_BIT 64 and the build fails:

    pyport.h:429:2: error: "LONG_BIT definition appears wrong for platform"

This override tells build.rs to use the *target* Python include dir
(p4a's python3 recipe include_root) instead of the host one. It patches
build.rs before the build starts. Keep the recipe fields in sync with
pythonforandroid/recipes/cryptography/__init__.py in python-for-android.
"""

from os.path import exists, join

from pythonforandroid.logger import info
from pythonforandroid.recipe import Recipe, RustCompiledComponentsRecipe


PATCH_OLD = (
    "    for python_include in env::split_paths(&python_includes) {\n"
    "        build.include(python_include);\n"
    "    }\n"
)

PATCH_NEW = (
    "    if let Ok(target_include) = env::var(\"CRYPTOGRAPHY_TARGET_PYTHON_INCLUDE\") {\n"
    "        build.include(target_include);\n"
    "    } else {\n"
    "        for python_include in env::split_paths(&python_includes) {\n"
    "            build.include(python_include);\n"
    "        }\n"
    "    }\n"
)


class CryptographyRecipe(RustCompiledComponentsRecipe):

    name = 'cryptography'
    version = '46.0.3'
    url = 'https://github.com/pyca/cryptography/archive/refs/tags/{version}.tar.gz'
    depends = ['openssl', 'cffi']

    def get_recipe_env(self, arch, **kwargs):
        env = super().get_recipe_env(arch, **kwargs)
        openssl_build_dir = self.get_recipe('openssl', self.ctx).get_build_dir(arch.arch)
        build_target = self.RUST_ARCH_CODES[arch.arch].upper().replace("-", "_")
        env["{}_OPENSSL_INCLUDE_DIR".format(build_target)] = join(openssl_build_dir, 'include')
        env["{}_OPENSSL_LIB_DIR".format(build_target)] = join(openssl_build_dir)
        python_recipe = Recipe.get_recipe('python3', self.ctx)
        env['CRYPTOGRAPHY_TARGET_PYTHON_INCLUDE'] = python_recipe.include_root(arch.arch)
        # maturin cannot infer the Android API level for the armeabi-v7a
        # target from the sysroot path, so it aborts with
        # "Failed to determine Android API level". Set it explicitly to the
        # NDK API we compile against (matches the android_<api> wheel tag).
        env['ANDROID_API_LEVEL'] = str(self.ctx.ndk_api)
        return env

    def prebuild_arch(self, arch):
        super().prebuild_arch(arch)
        build_rs = join(
            self.get_build_dir(arch.arch),
            'src', 'rust', 'cryptography-cffi', 'build.rs',
        )
        if not exists(build_rs):
            return
        with open(build_rs) as f:
            src = f.read()
        if PATCH_NEW in src:
            info("cryptography build.rs already patched")
            return
        if PATCH_OLD not in src:
            raise Exception(
                "cryptography build.rs: patch target not found; "
                "check the build.rs in the new cryptography release"
            )
        with open(build_rs, 'w') as f:
            f.write(src.replace(PATCH_OLD, PATCH_NEW))
        info("cryptography build.rs patched to use the target Python include dir")


recipe = CryptographyRecipe()
