# Multi-stage AutoCA v4 production image (C++20 exact engine + lean Python stdlib runtime)
FROM gcc:14-bookworm AS builder
WORKDIR /build
COPY autoca/cpp_engine/Makefile autoca/cpp_engine/tax_engine.cpp ./
RUN make CXXFLAGS="-std=c++20 -O3 -Wall -Wextra -Werror -pedantic -fno-exceptions"

FROM python:3.12-slim-bookworm AS runtime
RUN useradd --system --create-home --shell /usr/sbin/nologin autoca
WORKDIR /opt/autoca
COPY autoca/ ./autoca/
COPY --from=builder /build/tax_engine ./autoca/cpp_engine/tax_engine
RUN mkdir -p /data && chown -R autoca:autoca /data /opt/autoca
USER autoca
EXPOSE 8795
HEALTHCHECK --interval=30s --timeout=3s --retries=3 CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8795/ready', timeout=2)"
ENTRYPOINT ["python3", "-I", "-B", "autoca/backend/server.py", "--host", "127.0.0.1", "--port", "8795", "--db", "/data/autoca.db", "--workers", "4"]
