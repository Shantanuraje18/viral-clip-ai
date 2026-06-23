FROM python:3.12-slim

# Install system packages needed by ffmpeg, OpenCV, and MediaPipe
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps first (layer-cached unless requirements.txt changes)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# MediaPipe 0.10.3x dropped the legacy solutions.face_detection API we use.
# Pin to 0.10.14 which ships it. The URL below targets the cp312 manylinux wheel.
RUN pip install --no-cache-dir \
    "https://files.pythonhosted.org/packages/mediapipe-0.10.14-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl" \
    || pip install --no-cache-dir mediapipe==0.10.14

COPY . .

# Create storage directories
RUN mkdir -p storage/uploads storage/processed storage/subtitles

EXPOSE 8000
