# transcribe-cli (transcribe.cpp, de handy-computer) para correr Cohere Transcribe en esta Mac (amd64).
# Sale de ESP32-VAD/server/texto/Dockerfile: el código entra en el contexto en el commit fijado en
# construir.sh, la red solo se usa para los paquetes de Debian y cmake y la compilación corren sin red
# (RUN --network=none). -march=native: la imagen sirve para el procesador donde se construyó.
# La imagen final no tiene ffmpeg ni Python: el audio se prepara afuera (transcribir.py) y el contenedor
# corre sin red, de solo lectura y sin root.
FROM debian:bookworm-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake \
    && rm -rf /var/lib/apt/lists/*
COPY transcribe.cpp /src
RUN --network=none cmake -S /src -B /build -DCMAKE_BUILD_TYPE=Release -DTRANSCRIBE_BUILD_TESTS=OFF \
        -DTRANSCRIBE_USE_SYSTEM_BLAS=OFF > /tmp/cmake.log \
    && cmake --build /build -j 8 --target transcribe-cli > /tmp/build.log

# transcribe-cli solo necesita libc, libm, libstdc++ y libgcc_s, que ya vienen en la imagen base.
FROM debian:bookworm-slim
COPY --from=build /build/bin/transcribe-cli /usr/local/bin/transcribe-cli
USER 1000:1000
ENTRYPOINT ["/usr/local/bin/transcribe-cli"]
