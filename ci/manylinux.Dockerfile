ARG ARCH=x86_64
FROM ghcr.io/astral-sh/uv:0.13.13 AS uv
FROM quay.io/pypa/manylinux_2_28_${ARCH}
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/pylibtextcat-interpreters
COPY ci/prepare-pythons.sh /tmp/prepare-pythons.sh
RUN bash /tmp/prepare-pythons.sh
