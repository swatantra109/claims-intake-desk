# Names used by every AWS step. Run "source infra/names.sh" in each new Terminal window.
export AWS_PROFILE=claims              # your own sign-in, never a work one
export AWS_REGION=us-east-1            # one region for everything
export AWS_DEFAULT_REGION=$AWS_REGION  # some tools look at this name instead
export AWS_PAGER=""                    # print answers here, don't open a viewer
export ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
export TABLE=claims
export BUCKET=claims-$ACCOUNT          # a bucket name must be unique in the world
export QUEUE_URL=https://sqs.$AWS_REGION.amazonaws.com/$ACCOUNT/claims
export WORKFLOW=arn:aws:states:$AWS_REGION:${ACCOUNT}:stateMachine:claims
if [ -f build/ids.sh ]; then . build/ids.sh; fi  # ids that AWS made up for us
echo "Ready: region $AWS_REGION, bucket name ends in ${ACCOUNT: -4}"