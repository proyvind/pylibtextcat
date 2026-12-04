import shlex
import subprocess

from setuptools import Extension, setup


def flags(option):
    output = subprocess.check_output(
        ["pkg-config", option, "libexttextcat >= 3.4.9"], text=True
    )
    return shlex.split(output)


setup(ext_modules=[Extension(
    "_textcat", ["libtextcat.c"],
    extra_compile_args=[*flags("--cflags"), "-std=gnu23", "-Wall", "-Wextra"],
    extra_link_args=flags("--libs"),
)])
