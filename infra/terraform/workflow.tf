# The workflow, and what starts it: event, queue, queue for failures.
resource "aws_iam_role" "states" {
  name               = "${var.name}-states"
  assume_role_policy = file("${path.module}/../trust-states.json")
}

resource "aws_iam_role_policy" "states" {
  name = "run-steps"
  role = aws_iam_role.states.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = "lambda:InvokeFunction", Resource = "arn:aws:lambda:${local.region}:${local.account}:function:${var.name}-*" },
      local.tracing,
    ]
  })
}

resource "aws_sfn_state_machine" "claims" {
  name       = var.name
  role_arn   = aws_iam_role.states.arn
  definition = replace(file("${path.module}/../workflow.json"), "\"claims-", "\"${var.name}-")
  depends_on = [aws_iam_role_policy.states]

  tracing_configuration {
    enabled = true
  }
}

resource "aws_sqs_queue" "failed" {
  name                      = "${var.name}-failed"
  message_retention_seconds = 14 * 24 * 3600
}

resource "aws_sqs_queue" "claims" {
  name                       = var.name
  visibility_timeout_seconds = 180
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.failed.arn
    maxReceiveCount     = 3
  })
}

resource "aws_cloudwatch_event_rule" "submitted" {
  name          = "${var.name}-submitted"
  event_pattern = jsonencode({ source = ["${var.name}.form"], detail-type = ["ClaimSubmitted"] })
}

resource "aws_cloudwatch_event_target" "queue" {
  rule = aws_cloudwatch_event_rule.submitted.name
  arn  = aws_sqs_queue.claims.arn
}

resource "aws_sqs_queue_policy" "claims" {
  queue_url = aws_sqs_queue.claims.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "events.amazonaws.com" }
      Action    = "sqs:SendMessage"
      Resource  = aws_sqs_queue.claims.arn
      Condition = { ArnEquals = { "aws:SourceArn" = aws_cloudwatch_event_rule.submitted.arn } }
    }]
  })
}

locals {
  tracing = {
    Effect   = "Allow"
    Action   = ["xray:PutTraceSegments", "xray:PutTelemetryRecords", "xray:GetSamplingRules", "xray:GetSamplingTargets"]
    Resource = "*"
  }
}
