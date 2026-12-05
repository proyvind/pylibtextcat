import os
from pathlib import Path
import shlex
import shutil
import subprocess

from setuptools import Extension, setup
from setuptools.command.build_ext import build_ext
from setuptools.command.build_py import build_py
from setuptools.errors import SetupError


def pkg_config(option):
    try:
        result = subprocess.run(
            ["pkg-config", option, "libexttextcat >= 3.4.9"],
            check=True, capture_output=True, text=True,
        )
    except FileNotFoundError:
        raise SetupError("Building _textcat requires pkg-config on PATH") from None
    except subprocess.CalledProcessError as exc:
        raise SetupError("Building _textcat requires the libexttextcat >= 3.4.9 "
                         f"development files. {exc.stderr.strip()}") from None
    return result.stdout.strip()


class BuildTextCat(build_ext):
    def build_extension(self, extension):
        extension.extra_compile_args = [*shlex.split(pkg_config("--cflags")), "-std=gnu23", "-Wall", "-Wextra"]
        extension.extra_link_args = shlex.split(pkg_config("--libs"))
        datadir = "" if os.environ.get("PYLIBTEXTCAT_BUNDLE_DATA") else pkg_config("--variable=pkgdatadir")
        literal = "".join(f"\\{byte:03o}" for byte in os.fsencode(datadir))
        extension.define_macros = [("PYLIBTEXTCAT_DATADIR", f'"{literal}"')]
        # This single translation unit also depends on the selected pkg-config prefix.
        self.force = True
        super().build_extension(extension)


class BuildPython(build_py):
    def run(self):
        super().run()
        target = Path(self.build_lib) / "_pylibtextcat_data"
        if target.exists():
            shutil.rmtree(target)
        bundle = os.environ.get("PYLIBTEXTCAT_BUNDLE_DATA")
        if bundle:
            source = Path(bundle)
            config = source / "fpdb.conf"
            profiles = {line.split()[0] for raw in config.read_text("utf-8").splitlines()
                        if (line := raw.partition("#")[0].strip())}
            if not profiles or any(Path(name).name != name for name in profiles):
                raise SetupError("Expected a libexttextcat profile directory with flat filenames")
            target.mkdir(parents=True)
            for name in sorted(profiles | {"fpdb.conf", "UPSTREAM-LICENSE", "UPSTREAM-README"}):
                shutil.copyfile(source / name, target / name)


setup(ext_modules=[Extension("_textcat", ["libtextcat.c"])],
      cmdclass={"build_ext": BuildTextCat, "build_py": BuildPython})
