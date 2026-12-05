import shlex
import subprocess

from setuptools import Extension, setup
from setuptools.command.build_ext import build_ext
from setuptools.errors import SetupError


def flags(option):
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
    return shlex.split(result.stdout)


class BuildTextCat(build_ext):
    def build_extension(self, extension):
        extension.extra_compile_args = [*flags("--cflags"), "-std=gnu23", "-Wall", "-Wextra"]
        extension.extra_link_args = flags("--libs")
        super().build_extension(extension)


setup(ext_modules=[Extension("_textcat", ["libtextcat.c"])],
      cmdclass={"build_ext": BuildTextCat})
