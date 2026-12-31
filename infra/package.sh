#!/bin/sh
# Build one zip that holds our code and its libraries, made for Lambda's computers.
set -e
rm -rf build/zip build/claims.zip
mkdir -p build/zip
python -m pip install --quiet --target build/zip --requirement infra/lambda-requirements.txt \
  --platform manylinux_2_28_aarch64 --platform manylinux2014_aarch64 --python-version 3.13 --only-binary=:all:
cp -r app web build/zip/
(cd build/zip && zip -qr ../claims.zip . -x '*__pycache__*')
ls -lh build/claims.zip