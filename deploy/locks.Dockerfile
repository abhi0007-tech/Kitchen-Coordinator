# Compile on the Python/Linux target used by the deployed image and CI.
# Existing locks preserve verified versions until deliberately upgraded.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS compiler
WORKDIR /locks
RUN python -m pip install --no-cache-dir pip-tools==7.7.0
COPY backend/requirements.txt backend/requirements-dev.txt ./
COPY backend/requirements*.lock ./
ENV CUSTOM_COMPILE_COMMAND="docker build -f deploy/locks.Dockerfile --output type=local,dest=.local/locks ."
RUN pip-compile --generate-hashes --strip-extras --no-emit-index-url --no-emit-trusted-host --output-file requirements.lock requirements.txt \
    && pip-compile --generate-hashes --strip-extras --no-emit-index-url --no-emit-trusted-host --constraint requirements.lock --output-file requirements-dev.lock requirements-dev.txt

FROM scratch
COPY --from=compiler /locks/requirements.lock /locks/requirements-dev.lock /
