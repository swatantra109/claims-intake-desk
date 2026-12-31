#!/bin/sh
# Copy the JSON files to build/ with this account's own names filled in.
mkdir -p build
for FILE in infra/*.json; do
  sed "s/ACCOUNT_ID/$ACCOUNT/g; s/BUCKET_NAME/$BUCKET/g; s/REGION/$AWS_REGION/g" "$FILE" > "build/$(basename "$FILE")"
done
echo "Filled $(ls build/*.json | wc -l | tr -d ' ') files for account $ACCOUNT"