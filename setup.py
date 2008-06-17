#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Python Bindings for libtextcat
#
# Copyright (c) 2008 Per Øyvind Karlsen <peroyvind@mandriva.org>
# Copyright (c) 2003 WiseGuys Internet B.V.
#
# This library is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
#
# This library is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public
# License along with this library; if not, write to the Free Software
# Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
#
import sys, os
from warnings import warn
from setuptools import setup, Extension

descr = "Python bindings for libTextCat"
long_descr = """PylibTextCat provides a python interface for the libTextCat
library."""
version = '0.1'
version_define = [('VERSION', '"%s"' % version)]

# FIXME: Probably some nicer way to do this
if 'sdist' in sys.argv:
    os.system('bzr log . > ChangeLog')
c_files = ['libtextcat.c']
compile_args = []
warnflags = ['-Wall', '-Wextra']
compile_args.extend(warnflags)
link_args = ['-ltextcat']
extens=[Extension('libtextcat', c_files, extra_compile_args=compile_args, extra_link_args=link_args, define_macros=version_define)]

setup(
    name = "pylibtextcat",
    version = version,
    description = descr,
    author = "Per Øyvind Karlsen",
    author_email = "peroyvind@mandriva.org",
    url = "http://sourceforge.net/projects/lzmautils",
    license = 'LGPL 3 ',
    long_description = long_descr,
    platforms = sys.platform,
    classifiers = [
        'Development Status :: 3 - Alpha',
        'Programming Language :: Python',
        'Topic :: Software Development :: Libraries :: Python Modules',
        'Intended Audience :: Developers',
        'License :: OSI Approved :: GNU Library or Lesser General Public License (LGPL)',
        'Operating System :: POSIX :: Linux'
    ],
    ext_modules = extens,
    test_suite = 'tests',    
)

sys.exit(0)
