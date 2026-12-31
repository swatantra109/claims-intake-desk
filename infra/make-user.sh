#!/bin/bash
# Make a person who may sign in to the page: bash infra/make-user.sh handler1
# The password is typed by hand, so it never stands in a file, in the state or in Git.
set -eu
cd "$(dirname "$0")/.."
NAME=${1:-handler1}
export AWS_PROFILE=${AWS_PROFILE:-claims} AWS_REGION=${AWS_REGION:-us-east-1} AWS_PAGER=""

PEOPLE=$(terraform -chdir=infra/terraform output -raw people_id)
PAGE=$(terraform -chdir=infra/terraform output -raw page_address)

if aws cognito-idp admin-get-user --user-pool-id "$PEOPLE" --username "$NAME" > /dev/null 2>&1; then
  echo "$NAME exists already, so this gives them a new first password."
else
  aws cognito-idp admin-create-user --user-pool-id "$PEOPLE" --username "$NAME" --message-action SUPPRESS > /dev/null
  echo "Made the user $NAME."
fi

echo "Password: 8 or more characters, with a capital, a small letter, a number and a sign."
read -r -s -p "First password: " FIRST; echo
read -r -s -p "Once more: " AGAIN; echo
if [ "$FIRST" != "$AGAIN" ]; then
  echo "The two are different. Run the script again."
  exit 1
fi
aws cognito-idp admin-set-user-password --user-pool-id "$PEOPLE" --username "$NAME" --password "$FIRST"
echo "Done. Open $PAGE and sign in as $NAME."
