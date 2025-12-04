#!/bin/bash

# Build script for Lambda layers
set -e

LAYER_DIR="lambda-layers"
PYTHON_VERSION="python3.9"
PLATFORM="linux-x86_64"

# Create layer directory structure
echo "Creating layer directory structure..."
rm -rf $LAYER_DIR
mkdir -p $LAYER_DIR

# Build common layer
echo "Building common layer..."
mkdir -p "$LAYER_DIR/common/python/lib/$PYTHON_VERSION/site-packages"

pip install \
    --platform $PLATFORM \
    --target "$LAYER_DIR/common/python/lib/$PYTHON_VERSION/site-packages" \
    --implementation cp \
    --python-version cp39 \
    --only-binary=:all: \
    boto3==1.26.0 \
    aiohttp==3.8.0 \
    pydantic==2.0.0 \
    structlog==23.1.0

cd "$LAYER_DIR/common"
zip -r "../common.zip" .
cd - > /dev/null

# Build FFmpeg layer
echo "Building FFmpeg layer..."
mkdir -p "$LAYER_DIR/ffmpeg/bin"

# Note: In production, download actual FFmpeg binaries
# For now, create placeholder structure
touch "$LAYER_DIR/ffmpeg/bin/ffmpeg"
touch "$LAYER_DIR/ffmpeg/bin/ffprobe"
chmod +x "$LAYER_DIR/ffmpeg/bin"/*

cd "$LAYER_DIR/ffmpeg"
zip -r "../ffmpeg.zip" .
cd - > /dev/null

echo "All layers built successfully!"
ls -la $LAYER_DIR/*.zip