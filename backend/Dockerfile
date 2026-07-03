# SWAS mk-4 Backend Dockerfile
# Multi-stage: golang:1.25-bookworm → python:3.12-slim
# Target: linux/arm64 (OCI Ampere A1 free tier)

# ---------------------------------------------------------------------------
# Stage 1: Go tool compilation
# ---------------------------------------------------------------------------
FROM golang:1.25-bookworm AS tools-builder

# Install all ProjectDiscovery tools + extras
RUN go install github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest
RUN go install github.com/projectdiscovery/httpx/cmd/httpx@latest
RUN go install github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest
RUN go install github.com/projectdiscovery/notify/cmd/notify@latest
RUN go install github.com/lc/gau/v2/cmd/gau@latest
RUN go install github.com/tomnomnom/waybackurls@latest
RUN go install github.com/ffuf/ffuf/v2@latest
RUN go install github.com/hahwul/dalfox/v2@latest

# ---------------------------------------------------------------------------
# Stage 2: Python runtime
# ---------------------------------------------------------------------------
FROM python:3.12-slim

# Copy Go binaries from builder
COPY --from=tools-builder /go/bin/ /usr/local/bin/

# CRITICAL (BUG-01): Rename httpx binary BEFORE pip installs Python httpx library.
# pip's httpx[cli] installs its own 'httpx' CLI script at the same path
# and silently overwrites the security tool.
RUN mv /usr/local/bin/httpx /usr/local/bin/httpx-pd

# Install git (required for sqlmap clone) and other dependencies
RUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*

# Install sqlmap from git (latest)
RUN git clone --depth 1 https://github.com/sqlmapproject/sqlmap.git /opt/sqlmap
RUN printf '#!/bin/sh\nexec python3 /opt/sqlmap/sqlmap.py "$@"\n' \
    > /usr/local/bin/sqlmap && chmod +x /usr/local/bin/sqlmap

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install arjun separately (not in requirements.txt)
RUN pip install --no-cache-dir arjun

# Copy application code
COPY app/ ./app/

# Create scan data directory
RUN mkdir -p /data/scans

# Expose port
EXPOSE 8000

# Run uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
