# One role for each function, and only what its code really does.
locals {
  files = aws_s3_bucket.files.arn
  table = aws_dynamodb_table.status.arn

  may = {
    read = [
      { Action = "s3:GetObject", Resource = "${local.files}/uploads/*" },
      { Action = "s3:PutObject", Resource = "${local.files}/work/*" },
      { Action = "textract:AnalyzeExpense", Resource = "*" },
      { Action = "dynamodb:UpdateItem", Resource = local.table },
    ]
    mask = [
      { Action = "s3:GetObject", Resource = "${local.files}/work/*/read.json" },
      { Action = "s3:PutObject", Resource = ["${local.files}/work/*/masked.json", "${local.files}/work/*/names.json"] },
      { Action = "comprehend:DetectPiiEntities", Resource = "*" },
      { Action = "dynamodb:GetItem", Resource = local.table },
    ]
    extract = [ # the model step: masked text and photos, never names.json, never the table
      { Action = "s3:GetObject", Resource = ["${local.files}/work/*/masked.json", "${local.files}/uploads/*/photo-*"] },
      { Action = "s3:ListBucket", Resource = local.files },
      { Action = "s3:PutObject", Resource = "${local.files}/work/*/extract.json" },
      { Action = "ssm:GetParameter", Resource = "arn:aws:ssm:${local.region}:${local.account}:parameter${local.key_name}" },
    ]
    check = [
      { Action = "s3:GetObject", Resource = "${local.files}/work/*" },
      { Action = "s3:ListBucket", Resource = local.files },
      { Action = "s3:PutObject", Resource = "${local.files}/work/*/result.json" },
      { Action = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem"], Resource = local.table },
    ]
    ask    = [{ Action = "dynamodb:UpdateItem", Resource = local.table }]
    finish = [{ Action = "dynamodb:UpdateItem", Resource = local.table }]
    start = [
      { Action = "states:StartExecution", Resource = aws_sfn_state_machine.claims.arn },
      { Action = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"], Resource = aws_sqs_queue.claims.arn },
    ]
    api = [
      { Action = "s3:GetObject", Resource = ["${local.files}/uploads/*", "${local.files}/work/*"] },
      { Action = "s3:ListBucket", Resource = local.files },
      { Action = "s3:PutObject", Resource = ["${local.files}/uploads/*", "${local.files}/corrections/*"] },
      { Action = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:Scan", "dynamodb:UpdateItem"], Resource = local.table },
      { Action = "states:SendTaskSuccess", Resource = aws_sfn_state_machine.claims.arn },
      { Action = "events:PutEvents", Resource = "arn:aws:events:${local.region}:${local.account}:event-bus/default",
      Condition = { StringEquals = { "events:source" = "${var.name}.form" } } },
    ]
  }
}

resource "aws_iam_role" "step" {
  for_each           = local.may
  name               = "${var.name}-${each.key}"
  assume_role_policy = file("${path.module}/../trust-lambda.json")
}

resource "aws_iam_role_policy" "step" {
  for_each = local.may
  name     = "only-this"
  role     = aws_iam_role.step[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [for rule in each.value : merge({ Effect = "Allow" }, rule)],
      [local.tracing, {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.step[each.key].arn}:*"
      }],
    )
  })
}
