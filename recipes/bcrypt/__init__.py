"""Local override of python-for-android's bcrypt recipe.

bcrypt 3.1.7's setup.py uses ``setup_requires=["cffi>=1.1"]``. When the host
build starts, setuptools fetches the newest cffi egg from PyPI. cffi 2.1.x
needs pycparser at build time and fails inside that egg:

    ImportError: cannot import name '_pycparser' from 'cffi'
    ModuleNotFoundError: No module named 'pycparser'

The Android cffi recipe is pinned to 2.0.0. This override installs the host
build prerequisites (cffi 2.0.x and pycparser) into hostpython first, so
setuptools uses them and does not download the broken cffi 2.1.x egg.

Keep the recipe fields in sync with
pythonforandroid/recipes/bcrypt/__init__.py in python-for-android.
"""

from pythonforandroid.recipe import CompiledComponentsPythonRecipe, Recipe


class BCryptRecipe(CompiledComponentsPythonRecipe):
    name = 'bcrypt'
    version = '3.1.7'
    url = 'https://github.com/pyca/bcrypt/archive/{version}.tar.gz'
    depends = ['openssl', 'cffi']
    call_hostpython_via_targetpython = False
    hostpython_prerequisites = ['setuptools', 'cffi>=2.0.0,<2.1', 'pycparser']

    def get_recipe_env(self, arch):
        env = super().get_recipe_env(arch)

        openssl_recipe = Recipe.get_recipe('openssl', self.ctx)
        env['CFLAGS'] += openssl_recipe.include_flags(arch)
        env['LDFLAGS'] += openssl_recipe.link_dirs_flags(arch)
        env['LIBS'] = openssl_recipe.link_libs_flags()

        return env


recipe = BCryptRecipe()
