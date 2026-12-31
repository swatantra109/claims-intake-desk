# Eight functions from one zip, each with its own log.
locals {
  zip = "${path.module}/../../build/claims.zip"

  # The settings that only one function needs
  functions = {
    read    = {}
    mask    = {}
    extract = {}
    check   = {}
    ask     = {}
    finish  = {}
    start   = { WORKFLOW = aws_sfn_state_machine.claims.arn }
    api = {
      CLIENT_ID    = aws_cognito_user_pool_client.page.id
      LOGIN        = "https://${aws_cognito_user_pool_domain.login.domain}.auth.${local.region}.amazoncognito.com"
      EVENT_SOURCE = "${var.name}.form"
    }
  }
}

resource "aws_cloudwatch_log_group" "step" {
  for_each          = local.may
  name              = "/aws/lambda/${var.name}-${each.key}"
  retention_in_days = 14
}

resource "aws_lambda_function" "step" {
  for_each         = local.functions
  function_name    = "${var.name}-${each.key}"
  role             = aws_iam_role.step[each.key].arn
  runtime          = "python3.13"
  architectures    = ["arm64"]
  handler          = each.key == "api" ? "app.api.handler" : "app.handlers.${each.key}"
  filename         = local.zip
  source_code_hash = filebase64sha256(local.zip)
  timeout          = contains(["start", "api"], each.key) ? 30 : 120
  memory_size      = 1024
  depends_on       = [aws_iam_role_policy.step]

  environment {
    variables = merge({
      BUCKET         = aws_s3_bucket.files.id
      TABLE          = aws_dynamodb_table.status.name
      KEY_NAME       = local.key_name
      MODEL_PROVIDER = "claude"
      MODEL_ID       = "claude-haiku-5-5"
      SEND_PHOTOS    = "no"
    }, each.value)
  }
  tracing_config {
    mode = "Active"
  }
}

resource "aws_lambda_event_source_mapping" "queue" {
  function_name           = aws_lambda_function.step["start"].arn
  event_source_arn        = aws_sqs_queue.claims.arn
  batch_size              = 10
  function_response_types = ["ReportBatchItemFailures"]

  scaling_config {
    maximum_concurrency = 2
  }
}
