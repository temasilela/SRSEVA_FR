#!/usr/bin/env bash
# Render.com build script

# Install system dependencies for face_recognition
apt-get update
apt-get install -y cmake libboost-all-dev build-essential

# Install Python dependencies
pip install --upgrade pip
pip install -r requirements.txt
