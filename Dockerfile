FROM python:3.12-slim-bookworm
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/browsers PYTHONDONTWRITEBYTECODE=1 HOME=/tmp LANG=C.UTF-8
RUN pip install --no-cache-dir playwright==1.62.0 pypdf==6.21.4 \
 && playwright install --with-deps --only-shell chromium \
 && chmod -R a+rX /opt/browsers && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir requests==2.34.2 paho-mqtt==2.2.0
ARG VERSION=dev
ENV BEGIS_VERSION=${VERSION}
LABEL org.opencontainers.image.source="https://github.com/xUniverse/begis-paperless-sync" org.opencontainers.image.version="${VERSION}"
WORKDIR /app
COPY settings.py portal.py main.py test.py ./
USER 10001:10001
ENTRYPOINT ["python","-u","main.py"]
