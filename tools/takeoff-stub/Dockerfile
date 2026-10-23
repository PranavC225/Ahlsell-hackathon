# The take-off stub as a container: the Rust binary plus poppler's pdftotext.
#   docker build -t takeoff-stub .
#   docker run --rm -p 8080:8080 takeoff-stub
FROM rust:1-slim-bookworm AS build
WORKDIR /src
COPY Cargo.toml Cargo.lock ./
COPY src ./src
RUN cargo build --release --locked

FROM debian:bookworm-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends poppler-utils ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --system --uid 10001 takeoff
COPY --from=build /src/target/release/takeoff-stub /usr/local/bin/takeoff-stub
USER takeoff
EXPOSE 8080
ENTRYPOINT ["takeoff-stub", "serve", "--port", "8080"]
