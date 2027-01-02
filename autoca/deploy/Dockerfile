# Multi-stage AutoCA production image (C++20 exact engine + lean Python runtime with cryptography AES-256-GCM)
# NOTE: pin SHA-256 base-image digests during authorized CI/OCI release build.
FROM gcc:14-bookworm AS builder
WORKDIR /build
COPY autoca/cpp_engine/Makefile autoca/cpp_engine/tax_engine.cpp ./
RUN make CXXFLAGS="-std=c++20 -O3 -Wall -Wextra -Werror -pedantic -fno-exceptions -static-libstdc++ -static-libgcc"

FROM python:3.12-slim-bookworm AS runtime
RUN pip install --no-cache-dir "cryptography>=44.0.0,<50.0.0" && useradd --system --create-home --shell /usr/sbin/nologin autoca
WORKDIR /opt/autoca
COPY autoca/ ./autoca/
COPY integration/ ./integration/
COPY rulepacks/ ./rulepacks/
COPY --from=builder /build/tax_engine ./autoca/cpp_engine/tax_engine
RUN chmod -R a+rX,go-w /opt/autoca && mkdir -p /data && chown autoca:autoca /data && chmod 750 /data
USER autoca
EXPOSE 8795
STOPSIGNAL SIGTERM
HEALTHCHECK --interval=30s --timeout=3s --retries=3 CMD python3 -I -B -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8795/ready', timeout=2)"
ENTRYPOINT ["python3", "-I", "-B", "autoca/backend/server.py", "--host", "127.0.0.1", "--port", "8795", "--db", "/data/autoca.db", "--workers", "4"]
