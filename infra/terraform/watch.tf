# The dashboard, the alarm and the data checks from steps 31 and 32.
resource "aws_cloudwatch_dashboard" "claims" {
  dashboard_name = var.name
  dashboard_body = replace(replace(
  file("${path.module}/../dashboard.json"), "REGION", local.region), "claims-", "${var.name}-")
}

resource "aws_cloudwatch_metric_alarm" "failed" {
  alarm_name          = "${var.name}-failed"
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateNumberOfMessagesVisible"
  dimensions          = { QueueName = aws_sqs_queue.failed.name }
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
}

resource "aws_glue_catalog_database" "claims" {
  name = var.name
}

resource "aws_glue_catalog_table" "claims" {
  name          = "claims"
  database_name = aws_glue_catalog_database.claims.name
  table_type    = "EXTERNAL_TABLE"
  parameters    = { classification = "json" }

  storage_descriptor {
    location      = "s3://${aws_s3_bucket.files.id}/tables/claims/"
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"

    ser_de_info {
      serialization_library = "org.openx.data.jsonserde.JsonSerDe"
    }
    dynamic "columns" {
      for_each = jsondecode(file("${path.module}/../glue-table.json")).StorageDescriptor.Columns
      content {
        name = columns.value.Name
        type = columns.value.Type
      }
    }
  }
}

resource "aws_glue_data_quality_ruleset" "claims" {
  name    = var.name
  ruleset = file("${path.module}/../quality-rules.txt")

  target_table {
    database_name = aws_glue_catalog_database.claims.name
    table_name    = aws_glue_catalog_table.claims.name
  }
}

resource "aws_iam_role" "glue" {
  name               = "${var.name}-glue"
  assume_role_policy = file("${path.module}/../trust-glue.json")
}

resource "aws_iam_role_policy" "glue" {
  name = "check-data"
  role = aws_iam_role.glue.id
  policy = replace(replace(replace(file("${path.module}/../glue-policy.json"),
  "BUCKET_NAME", aws_s3_bucket.files.id), "ACCOUNT_ID", local.account), "REGION", local.region)
}
